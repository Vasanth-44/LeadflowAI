const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const RATE_LIMIT_WINDOW_MS = 60_000;
const RATE_LIMIT_MAX_REQUESTS = 10;
const ipHits = new Map<string, number[]>();

export interface InquiryHandlerResult {
  status: number;
  body: { ok: true; status: "received" } | { ok: false; error: string };
}

export function resetInquiryRateLimit(): void {
  ipHits.clear();
}

function isRateLimited(ip: string): boolean {
  const now = Date.now();
  const cutoff = now - RATE_LIMIT_WINDOW_MS;
  const recent = (ipHits.get(ip) ?? []).filter((ts) => ts > cutoff);
  if (recent.length >= RATE_LIMIT_MAX_REQUESTS) {
    ipHits.set(ip, recent);
    return true;
  }
  recent.push(now);
  ipHits.set(ip, recent);
  return false;
}

function cleanStr(value: unknown, maxLen: number): string | null {
  if (typeof value !== "string") return null;
  const trimmed = value.trim();
  if (!trimmed) return null;
  return trimmed.slice(0, maxLen);
}

function extractFastApiError(data: Record<string, unknown>, fallback: string): string {
  if (typeof data.detail === "string" && data.detail.trim()) {
    return data.detail.trim();
  }
  if (Array.isArray(data.detail) && data.detail.length > 0) {
    const msgs = data.detail
      .map((item) =>
        item && typeof item === "object" && "msg" in item && typeof item.msg === "string"
          ? item.msg
          : null
      )
      .filter((msg): msg is string => Boolean(msg));
    if (msgs.length > 0) {
      return msgs.join("; ");
    }
  }
  if (typeof data.message === "string" && data.message.trim()) {
    return data.message.trim();
  }
  return fallback;
}

export async function handleInquirySubmission(
  request: Request,
  options?: {
    fetchImpl?: typeof fetch;
    env?: Record<string, string | undefined>;
  }
): Promise<InquiryHandlerResult> {
  const fetchFn = options?.fetchImpl ?? fetch;
  const env = options?.env ?? process.env;

  const contentLength = Number(request.headers.get("content-length") || "0");
  if (contentLength > 32_768) {
    return {
      status: 413,
      body: { ok: false, error: "Request payload is too large." },
    };
  }

  const clientIp =
    request.headers.get("x-forwarded-for")?.split(",")[0]?.trim() ||
    request.headers.get("x-real-ip") ||
    "local";

  if (isRateLimited(clientIp)) {
    return {
      status: 429,
      body: {
        ok: false,
        error: "Too many submissions. Please wait a minute and try again.",
      },
    };
  }

  let body: Record<string, unknown>;
  try {
    body = (await request.json()) as Record<string, unknown>;
  } catch {
    return {
      status: 400,
      body: { ok: false, error: "Invalid JSON request body." },
    };
  }

  // Honeypot spam guard
  if (cleanStr(body.website_url_confirm, 200)) {
    return {
      status: 400,
      body: { ok: false, error: "Invalid form submission." },
    };
  }

  const name = cleanStr(body.name, 120);
  const email = cleanStr(body.email, 255)?.toLowerCase() ?? null;
  const phone = cleanStr(body.phone, 20);
  const company = cleanStr(body.company, 120);
  const industry = cleanStr(body.industry, 100);
  const projectType = cleanStr(body.project_type, 100);
  const requirement = cleanStr(body.requirement, 5000);
  const timeline = cleanStr(body.timeline, 100);
  const additionalNotes = cleanStr(body.additional_notes, 3000);
  const budgetCurrency = cleanStr(body.budget_currency, 10)?.toUpperCase() || "INR";
  const rawSource = cleanStr(body.source, 40);
  const source = rawSource === "embedded_form" ? "embedded_form" : "hosted_form";
  const rawAgency = cleanStr(body.agency_slug, 64)?.toLowerCase() ?? "default";
  const agencySlug = /^[a-z0-9-]+$/.test(rawAgency) ? rawAgency : "default";
  const idempotencyKey = cleanStr(body.idempotency_key, 120) || crypto.randomUUID();

  if (!name) {
    return { status: 400, body: { ok: false, error: "Full name is required." } };
  }
  if (!email || !EMAIL_REGEX.test(email)) {
    return {
      status: 400,
      body: { ok: false, error: "A valid email address is required." },
    };
  }
  if (!requirement) {
    return {
      status: 400,
      body: { ok: false, error: "Please describe your project requirement." },
    };
  }

  let budget: number | null = null;
  if (body.budget !== undefined && body.budget !== null && body.budget !== "") {
    const parsed = Number(body.budget);
    if (!Number.isFinite(parsed) || parsed < 0) {
      return {
        status: 400,
        body: { ok: false, error: "Estimated budget must be a valid non-negative number." },
      };
    }
    budget = parsed;
  }

  const rawBackendUrl = env.BACKEND_INTERNAL_URL?.trim();
  if (!rawBackendUrl) {
    return {
      status: 500,
      body: {
        ok: false,
        error: "Server configuration error: BACKEND_INTERNAL_URL is not configured.",
      },
    };
  }

  let backendBaseUrl: string;
  try {
    const parsedUrl = new URL(rawBackendUrl);
    if (parsedUrl.protocol !== "http:" && parsedUrl.protocol !== "https:") {
      throw new Error("Invalid protocol");
    }
    backendBaseUrl = rawBackendUrl.replace(/\/$/, "");
  } catch {
    return {
      status: 500,
      body: {
        ok: false,
        error: "Server configuration error: BACKEND_INTERNAL_URL is invalid.",
      },
    };
  }

  const intakeSecret = env.INTAKE_WEBHOOK_SECRET?.trim() || "";
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };
  if (intakeSecret) {
    headers["X-Intake-Secret"] = intakeSecret;
  }

  try {
    const upstream = await fetchFn(`${backendBaseUrl}/api/v1/intake`, {
      method: "POST",
      headers,
      body: JSON.stringify({
        name,
        email,
        phone,
        company,
        industry,
        project_type: projectType,
        source,
        requirement,
        budget,
        budget_currency: budgetCurrency,
        timeline,
        additional_notes: additionalNotes,
        idempotency_key: idempotencyKey,
        agency_slug: agencySlug,
      }),
      signal: AbortSignal.timeout(55_000),
      cache: "no-store",
    });

    const data = (await upstream.json().catch(() => ({}))) as Record<string, unknown>;

    if (upstream.status === 201 || upstream.status === 200 || upstream.ok) {
      return {
        status: upstream.status === 200 ? 200 : 201,
        body: { ok: true, status: "received" },
      };
    }

    if (upstream.status === 400 || upstream.status === 422) {
      return {
        status: upstream.status,
        body: {
          ok: false,
          error: extractFastApiError(
            data,
            "Please check your inquiry details and try again."
          ),
        },
      };
    }

    if (upstream.status === 401) {
      return {
        status: 502,
        body: {
          ok: false,
          error: "Inquiry intake authentication failed. Please contact the workspace administrator.",
        },
      };
    }

    if (upstream.status === 404) {
      return {
        status: 404,
        body: {
          ok: false,
          error: "Workspace for this inquiry form was not found.",
        },
      };
    }

    if (upstream.status === 409) {
      return {
        status: 409,
        body: {
          ok: false,
          error: "We have already received this exact project inquiry from your email.",
        },
      };
    }

    if (upstream.status === 429) {
      return {
        status: 429,
        body: {
          ok: false,
          error: "Too many inquiry requests. Please wait a moment and try again.",
        },
      };
    }

    return {
      status: 503,
      body: {
        ok: false,
        error: "Unable to process your inquiry right now. Please try again shortly.",
      },
    };
  } catch {
    return {
      status: 503,
      body: {
        ok: false,
        error: "Our inquiry backend service is temporarily unreachable. Please try again shortly.",
      },
    };
  }
}
