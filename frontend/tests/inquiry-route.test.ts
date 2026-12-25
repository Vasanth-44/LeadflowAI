import assert from "node:assert/strict";
import { beforeEach, describe, it } from "node:test";
import {
  handleInquirySubmission,
  resetInquiryRateLimit,
} from "../lib/inquiry-handler.ts";

function buildRequest(
  body: Record<string, unknown>,
  headers?: Record<string, string>
): Request {
  return new Request("http://localhost:3000/api/inquiries", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...headers,
    },
    body: JSON.stringify(body),
  });
}

const VALID_PAYLOAD = {
  name: "Priya Sharma",
  email: "Priya@AcmeCorp.example",
  phone: "+91 9876543210",
  company: "Acme Corp",
  industry: "Technology / SaaS",
  project_type: "CRM & Workflow Automation",
  source: "hosted_form",
  requirement: "Need AI lead scoring integrated with PostgreSQL and HubSpot.",
  budget: "125000",
  budget_currency: "inr",
  timeline: "Within 1 month",
  additional_notes: "Prefer weekly demos",
  idempotency_key: "inq-test-001",
  agency_slug: "acme-digital",
  website_url_confirm: "",
};

const TEST_ENV = {
  BACKEND_INTERNAL_URL: "https://leadflowai-eh3w.onrender.com/",
  INTAKE_WEBHOOK_SECRET: "super-secret-intake-token",
};

describe("/api/inquiries -> FastAPI /api/v1/intake", () => {
  beforeEach(() => {
    resetInquiryRateLimit();
  });

  it("forwards all fields with X-Intake-Secret and returns 201 on successful intake", async () => {
    let calledUrl = "";
    let calledHeaders: Record<string, string> = {};
    let forwardedBody: Record<string, unknown> = {};

    const mockFetch: typeof fetch = async (input, init) => {
      calledUrl = String(input);
      calledHeaders = (init?.headers as Record<string, string>) ?? {};
      forwardedBody = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
      return new Response(JSON.stringify({ id: 42 }), {
        status: 201,
        headers: { "Content-Type": "application/json" },
      });
    };

    const res = await handleInquirySubmission(buildRequest(VALID_PAYLOAD), {
      fetchImpl: mockFetch,
      env: TEST_ENV,
    });

    assert.equal(res.status, 201);
    assert.deepEqual(res.body, { ok: true, status: "received" });
    assert.equal(calledUrl, "https://leadflowai-eh3w.onrender.com/api/v1/intake");
    assert.equal(calledHeaders["X-Intake-Secret"], "super-secret-intake-token");
    assert.deepEqual(forwardedBody, {
      name: "Priya Sharma",
      email: "priya@acmecorp.example",
      phone: "+91 9876543210",
      company: "Acme Corp",
      industry: "Technology / SaaS",
      project_type: "CRM & Workflow Automation",
      source: "hosted_form",
      requirement: "Need AI lead scoring integrated with PostgreSQL and HubSpot.",
      budget: 125000,
      budget_currency: "INR",
      timeline: "Within 1 month",
      additional_notes: "Prefer weekly demos",
      idempotency_key: "inq-test-001",
      agency_slug: "acme-digital",
    });
  });

  it("returns 200 on idempotent replay", async () => {
    const mockFetch: typeof fetch = async () =>
      new Response(JSON.stringify({ id: 42 }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });

    const res = await handleInquirySubmission(buildRequest(VALID_PAYLOAD), {
      fetchImpl: mockFetch,
      env: TEST_ENV,
    });

    assert.equal(res.status, 200);
    assert.deepEqual(res.body, { ok: true, status: "received" });
  });

  it("returns 500 with a clear error when BACKEND_INTERNAL_URL is missing", async () => {
    let fetchCalled = false;
    const mockFetch: typeof fetch = async () => {
      fetchCalled = true;
      return new Response("{}", { status: 201 });
    };

    const res = await handleInquirySubmission(buildRequest(VALID_PAYLOAD), {
      fetchImpl: mockFetch,
      env: { INTAKE_WEBHOOK_SECRET: "secret" },
    });

    assert.equal(fetchCalled, false);
    assert.equal(res.status, 500);
    assert.equal(res.body.ok, false);
    if (!res.body.ok) {
      assert.match(res.body.error, /BACKEND_INTERNAL_URL/);
    }
  });

  it("handles 401 intake authentication failure safely without exposing secret", async () => {
    const mockFetch: typeof fetch = async () =>
      new Response(JSON.stringify({ detail: "Invalid or missing intake authentication header" }), {
        status: 401,
        headers: { "Content-Type": "application/json" },
      });

    const res = await handleInquirySubmission(buildRequest(VALID_PAYLOAD), {
      fetchImpl: mockFetch,
      env: TEST_ENV,
    });

    assert.equal(res.status, 502);
    assert.equal(res.body.ok, false);
    if (!res.body.ok) {
      assert.doesNotMatch(res.body.error, /super-secret-intake-token/);
      assert.match(res.body.error, /authentication/i);
    }
  });

  it("returns 409 on duplicate inquiry", async () => {
    const mockFetch: typeof fetch = async () =>
      new Response(JSON.stringify({ detail: "Duplicate lead" }), {
        status: 409,
        headers: { "Content-Type": "application/json" },
      });

    const res = await handleInquirySubmission(buildRequest(VALID_PAYLOAD), {
      fetchImpl: mockFetch,
      env: TEST_ENV,
    });

    assert.equal(res.status, 409);
    assert.deepEqual(res.body, {
      ok: false,
      error: "We have already received this exact project inquiry from your email.",
    });
  });

  it("returns 404 when agency slug does not exist", async () => {
    const mockFetch: typeof fetch = async () =>
      new Response(JSON.stringify({ detail: "Workspace not found" }), {
        status: 404,
        headers: { "Content-Type": "application/json" },
      });

    const res = await handleInquirySubmission(buildRequest(VALID_PAYLOAD), {
      fetchImpl: mockFetch,
      env: TEST_ENV,
    });

    assert.equal(res.status, 404);
    assert.equal(res.body.ok, false);
  });

  it("forwards 422 FastAPI validation messages and rejects invalid local input with 400", async () => {
    const localBad = await handleInquirySubmission(
      buildRequest({ ...VALID_PAYLOAD, email: "bad-email" }),
      { env: TEST_ENV }
    );
    assert.equal(localBad.status, 400);
    assert.equal(localBad.body.ok, false);

    const mockFetch422: typeof fetch = async () =>
      new Response(
        JSON.stringify({ detail: [{ msg: "Value error, requirement too short" }] }),
        { status: 422, headers: { "Content-Type": "application/json" } }
      );

    const upstreamBad = await handleInquirySubmission(buildRequest(VALID_PAYLOAD), {
      fetchImpl: mockFetch422,
      env: TEST_ENV,
    });
    assert.equal(upstreamBad.status, 422);
    assert.deepEqual(upstreamBad.body, {
      ok: false,
      error: "Value error, requirement too short",
    });
  });

  it("returns 429 when backend rate limits intake", async () => {
    const mockFetch: typeof fetch = async () =>
      new Response(JSON.stringify({ detail: "Rate limit exceeded" }), {
        status: 429,
        headers: { "Content-Type": "application/json" },
      });

    const res = await handleInquirySubmission(buildRequest(VALID_PAYLOAD), {
      fetchImpl: mockFetch,
      env: TEST_ENV,
    });
    assert.equal(res.status, 429);
    assert.equal(res.body.ok, false);
  });

  it("returns 503 when backend is unreachable or returns 5xx", async () => {
    const offlineFetch: typeof fetch = async () => {
      throw new Error("ECONNREFUSED");
    };
    const offlineRes = await handleInquirySubmission(buildRequest(VALID_PAYLOAD), {
      fetchImpl: offlineFetch,
      env: TEST_ENV,
    });
    assert.equal(offlineRes.status, 503);
    assert.equal(offlineRes.body.ok, false);

    const serverErrFetch: typeof fetch = async () =>
      new Response("Internal Server Error", { status: 500 });
    const serverErrRes = await handleInquirySubmission(buildRequest(VALID_PAYLOAD), {
      fetchImpl: serverErrFetch,
      env: TEST_ENV,
    });
    assert.equal(serverErrRes.status, 503);
    assert.equal(serverErrRes.body.ok, false);
  });

  it("blocks honeypot spam submissions before contacting backend", async () => {
    let fetchCalled = false;
    const mockFetch: typeof fetch = async () => {
      fetchCalled = true;
      return new Response("{}", { status: 201 });
    };

    const res = await handleInquirySubmission(
      buildRequest({ ...VALID_PAYLOAD, website_url_confirm: "https://bot-link.example" }),
      { fetchImpl: mockFetch, env: TEST_ENV }
    );
    assert.equal(fetchCalled, false);
    assert.equal(res.status, 400);
    assert.equal(res.body.ok, false);
  });
});
