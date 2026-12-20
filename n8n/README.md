# LEADFLOW AI — n8n Automation Workflows

This directory contains the versioned n8n workflow definitions for **LEADFLOW AI**.

## Workflows

1. **`leadflow-ai-qualification.json`** (`id: C77wdMtrjzmqCF9I`, name: `LeadFLow AI`)
   - **Webhook Path:** `POST /webhook/lead-intake` (`responseMode: responseNode`)
   - **Flow:**
     1. `Webhook` receives an incoming JSON lead payload.
     2. `Verify Webhook Auth` + `Is Authorized?` checks `X-Webhook-Secret` against `N8N_WEBHOOK_SECRET` when configured (`HTTP 401` on mismatch; open in local dev when unset).
     3. `Validate Lead Payload` (Code) normalizes fields and validates `name`, `email`, `phone`, `source`, `requirement`, and non-negative `budget`.
     4. `Is Lead Valid?` (If) rejects invalid payloads early with `Respond - Validation Error` (`HTTP 400`).
     5. `Create Lead - FastAPI` (HTTP Request, `retryOnFail: false`, `timeout: 10000`) calls `POST {LEADFLOW_API_BASE_URL}/api/v1/leads`.
        - Network failure → `Respond - Backend Unavailable` (`HTTP 503`).
     6. `Handle Create Lead Result` (Switch):
        - `201` (`CREATED`) → `Qualify Lead - Gemini AI`
        - `409` (`DUPLICATE`) → `Respond - Duplicate Lead` (`HTTP 409`)
        - Fallback (`CREATE_ERROR`) → `Respond - Create Lead Error`
     7. `Qualify Lead - Gemini AI` (HTTP Request, `retryOnFail: false`, `timeout: 180000`) calls `POST {LEADFLOW_API_BASE_URL}/api/v1/leads/{lead_id}/qualify`.
     8. `Handle AI Result` (If `statusCode == 201`):
        - `false` or network failure → `Respond - Gemini Failure` (`HTTP 502`, preserving `lead_created: true` and `lead_id`).
        - `true` → `Route Lead by Priority`
     9. `Route Lead by Priority` (Switch on `body.status`):
        - `HOT` → `HOT - Sales Queue` (`routing_action = HIGH_PRIORITY_NOTIFICATION`, `queue = sales_high_priority`)
        - `WARM` → `WARM - Follow-up Queue` (`routing_action = FOLLOW_UP_REQUIRED`, `queue = sales_follow_up`)
        - `COLD` → `COLD - Nurture Queue` (`routing_action = NURTURE_LEAD`, `queue = marketing_nurture`)
        - Fallback (`UNKNOWN`) → `Fallback - Unknown Priority` (`routing_action = MANUAL_REVIEW_REQUIRED`, `queue = manual_review`)
     10. `Prepare Notification Alert` → `Should Send Telegram Alert?` → optional `Send Telegram HOT Alert` (non-blocking if Telegram is unconfigured or unavailable) → `Respond - Qualification Success` (`HTTP 201`).

2. **`leadflow-error-handler.json`** (`id: LeadflowErrorHandler01`, name: `LEADFLOW AI - Error Handler`)
   - Configured as `errorWorkflow` on `LeadFLow AI`.
   - `Error Trigger` → `Sanitize Error Context` redacts API keys (`AIza...`), bearer tokens, and email addresses while capturing `workflow_id`, `execution_id`, `failed_node`, and `recorded_at`.

## Retry & Idempotency Policy

- `retryOnFail` is disabled (`false`) on both `Create Lead - FastAPI` and `Qualify Lead - Gemini AI` to prevent duplicate database inserts and duplicate Gemini API calls.
- Repeated identical submissions (`email` + `requirement`) return `409 Conflict` from FastAPI and short-circuit before qualification.

## Security & Notifications Configuration

- Set `N8N_WEBHOOK_SECRET` in `.env` to enforce `X-Webhook-Secret` authentication on `POST /webhook/lead-intake`.
- Optionally set `N8N_TELEGRAM_BOT_TOKEN` and `N8N_TELEGRAM_CHAT_ID` in `.env` to dispatch live Telegram alerts for `HOT` leads.
- Set `LEADFLOW_API_BASE_URL=http://backend:8000` when running FastAPI in Docker Compose, or omit (defaults to `http://host.docker.internal:8000`) when running FastAPI on the Windows host.
