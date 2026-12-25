# LEADFLOW AI — n8n Automation Workflows

This directory contains the versioned n8n workflow definitions for **LEADFLOW AI**.

## Workflows

1. **`leadflow-ai-qualification.json`** (`id: C77wdMtrjzmqCF9I`, name: `LeadFLow AI`)
   - **Webhook Path:** `POST /webhook/lead-intake` (`responseMode: responseNode`)
   - **Flow:**
     1. `Webhook` receives an incoming JSON lead payload.
     2. `Verify Webhook Auth` + `Is Authorized?` checks `X-Webhook-Secret` against `N8N_WEBHOOK_SECRET` when configured (`HTTP 401` on mismatch; open in local dev when unset).
     3. `Validate Lead Payload` (Code) normalizes core and optional inquiry fields (`company`, `industry`, `project_type`, `budget_currency`, `timeline`, `additional_notes`, `idempotency_key`, `agency_slug`, `fast_ack`) and validates `name`, `email`, `phone`, `source`, `requirement`, and non-negative `budget`.
     4. `Is Lead Valid?` (If) rejects invalid payloads early with `Respond - Validation Error` (`HTTP 400`).
     5. `Create Lead - FastAPI` (HTTP Request, `retryOnFail: false`, `timeout: 10000`) calls `POST {LEADFLOW_API_BASE_URL}/api/v1/leads`.
        - Network failure → `Respond - Backend Unavailable` (`HTTP 503`).
     6. `Handle Create Lead Result` (Switch):
        - `201` / `200` replay (`CREATED`) → `Prepare Customer Email`
        - `409` (`DUPLICATE`) → `Respond - Duplicate Lead` (`HTTP 409`)
        - Fallback (`CREATE_ERROR`) → `Respond - Create Lead Error`
     7. `Prepare Customer Email` → `Has Customer Email?` → `Check Email Idempotency` (`POST /api/v1/leads/{id}/notifications/prepare`) → `Should Send Customer Email?` → `Send Customer Confirmation Email` (`Leadflow Mailpit SMTP`) → `Record Email Sent` / `Record Email Failed` (`PATCH /api/v1/notifications/{id}`).
     8. `Is Already Qualified Replay?`:
        - Replay already qualified → `Respond - Idempotent Replay` (`HTTP 200`, skipping duplicate Gemini call and duplicate email).
        - New lead + `fast_ack: true` (used by `/submit-inquiry`) → `Respond - Inquiry Accepted` (`HTTP 201`) immediately after lead persistence + confirmation email, then continues to Gemini qualification in the background.
        - Direct synchronous caller (`fast_ack: false`) → proceeds directly to `Qualify Lead - Gemini AI` before responding.
     9. `Qualify Lead - Gemini AI` (`retryOnFail: false`, `timeout: 240000`) calls `POST {LEADFLOW_API_BASE_URL}/api/v1/leads/{lead_id}/qualify`.
     10. `Handle AI Result` → `Route Lead by Priority` (`HOT`, `WARM`, `COLD`, `UNKNOWN`) → `Prepare Notification Alert` → `Should Send Telegram Alert?` → optional non-blocking `Send Telegram HOT Alert` → `Respond - Qualification Success` (`HTTP 201` for sync callers).

2. **`leadflow-error-handler.json`** (`id: LeadflowErrorHandler01`, name: `LEADFLOW AI - Error Handler`)
   - Configured as `errorWorkflow` on `LeadFLow AI`.
   - `Error Trigger` → `Sanitize Error Context` redacts API keys, bearer tokens, and email addresses while capturing `workflow_id`, `execution_id`, `failed_node`, and `recorded_at`.

## Local Email Testing (Mailpit)

- Docker Compose runs `mailpit` on SMTP port `1025` (`mailpit:1025` inside Docker) and Web UI **`http://localhost:8025`**.
- n8n credential `Leadflow Mailpit SMTP` (`id: leadflow-smtp-01`) points to `mailpit:1025` for safe local testing without sending real emails.
- For production deployment, update the `Leadflow Mailpit SMTP` credential in the n8n UI to your production SMTP provider and set `SMTP_FROM_EMAIL` / `BUSINESS_NAME` environment variables.
