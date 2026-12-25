import { NextRequest, NextResponse } from "next/server";

const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const RATE_LIMIT_WINDOW_MS = 60_000;
const RATE_LIMIT_MAX_REQUESTS = 10;
const ipHits = new Map<string, number[]>();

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

export async function POST(request: NextRequest) {
  const contentLength = Number(request.headers.get("content-length") || "0");
  if (contentLength > 32_768) {
    return NextResponse.json(
      { ok: false, error: "Request payload is too large." },
      { status: 413 }
    );
  }

  const clientIp =
    request.headers.get("x-forwarded-for")?.split(",")[0]?.trim() ||
    request.headers.get("x-real-ip") ||
    "local";

  if (isRateLimited(clientIp)) {
    return NextResponse.json(
      { ok: false, error: "Too many submissions. Please wait a minute and try again." },
      { status: 429 }
    );
  }

  let body: Record<string, unknown>;
  try {
    body = (await request.json()) as Record<string, unknown>;
  } catch {
    return NextResponse.json(
      { ok: false, error: "Invalid JSON request body." },
      { status: 400 }
    );
  }

  // Honeypot spam guard
  if (cleanStr(body.website_url_confirm, 200)) {
    return NextResponse.json(
      { ok: false, error: "Invalid form submission." },
      { status: 400 }
    );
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
  const idempotencyKey =
    cleanStr(body.idempotency_key, 120) || crypto.randomUUID();

  if (!name) {
    return NextResponse.json(
      { ok: false, error: "Full name is required." },
      { status: 400 }
    );
  }
  if (!email || !EMAIL_REGEX.test(email)) {
    return NextResponse.json(
      { ok: false, error: "A valid email address is required." },
      { status: 400 }
    );
  }
  if (!requirement) {
    return NextResponse.json(
      { ok: false, error: "Please describe your project requirement." },
      { status: 400 }
    );
  }

  let budget: number | null = null;
  if (body.budget !== undefined && body.budget !== null && body.budget !== "") {
    const parsed = Number(body.budget);
    if (!Number.isFinite(parsed) || parsed < 0) {
      return NextResponse.json(
        { ok: false, error: "Estimated budget must be a valid non-negative number." },
        { status: 400 }
      );
    }
    budget = parsed;
  }

  const webhookUrl =
    process.env.N8N_WEBHOOK_URL || "http://127.0.0.1:5678/webhook/lead-intake";
  const webhookSecret = process.env.N8N_WEBHOOK_SECRET?.trim() || "";

  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };
  if (webhookSecret) {
    headers["X-Webhook-Secret"] = webhookSecret;
  }

  try {
    const upstream = await fetch(webhookUrl, {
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
        fast_ack: true,
      }),
      signal: AbortSignal.timeout(30_000),
      cache: "no-store",
    });

    const data = (await upstream.json().catch(() => ({}))) as Record<string, unknown>;

    // Even if AI qualification failed downstream, preserve confirmation when lead_created is true
    if (upstream.ok || data.lead_created === true) {
      return NextResponse.json(
        { ok: true, status: "received" },
        { status: 201 }
      );
    }

    if (upstream.status === 409) {
      return NextResponse.json(
        {
          ok: false,
          error: "We have already received this exact project inquiry from your email.",
        },
        { status: 409 }
      );
    }

    if (upstream.status === 400) {
      const msg =
        typeof data.message === "string"
          ? data.message
          : "Please check your inquiry details and try again.";
      return NextResponse.json({ ok: false, error: msg }, { status: 400 });
    }

    return NextResponse.json(
      {
        ok: false,
        error: "Unable to process your inquiry right now. Please try again shortly.",
      },
      { status: 503 }
    );
  } catch {
    return NextResponse.json(
      {
        ok: false,
        error: "Our inquiry automation service is temporarily unreachable. Please try again shortly.",
      },
      { status: 503 }
    );
  }
}
