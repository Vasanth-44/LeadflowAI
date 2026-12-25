"use client";

import React, { useCallback, useEffect, useState } from "react";
import { ExternalLink, Loader2, Play, RefreshCw, RotateCcw, ShieldCheck, Workflow } from "lucide-react";
import { useAuth } from "@/components/AppShell";
import {
  ApiError,
  listOutboxEvents,
  processOutboxEvents,
  retryOutboxEvent,
} from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { OutboxEventItem } from "@/lib/types";

const PIPELINE_STEPS = [
  { step: "01", name: "Webhook Intake", detail: "POST /webhook/lead-intake receives inbound customer enquiry payloads." },
  { step: "02", name: "Header Authentication", detail: "Verify Webhook Auth checks X-Webhook-Secret against N8N_WEBHOOK_SECRET." },
  { step: "03", name: "Payload Validation", detail: "Validates required fields, email/phone format, and non-negative budget." },
  { step: "04", name: "Idempotent Lead Persistence", detail: "FastAPI persists lead + transactional Outbox event atomically." },
  { step: "05", name: "Gemini AI + Deterministic Scoring", detail: "Gemini extracts structured signals; Python calculates 0–100 score." },
  { step: "06", name: "Priority Routing & Notifications", detail: "Routes HOT/WARM/COLD, sends Mailpit/SMTP email, and optional Telegram alert." },
];

export default function AutomationPage() {
  const { user } = useAuth();
  const canRetry = user?.role === "OWNER" || user?.role === "ADMIN";
  const n8nUrl = process.env.NEXT_PUBLIC_N8N_URL || "http://localhost:5678";

  const [events, setEvents] = useState<OutboxEventItem[]>([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [processing, setProcessing] = useState(false);
  const [retryingId, setRetryingId] = useState<number | null>(null);
  const [banner, setBanner] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadOutbox = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const rows = await listOutboxEvents(statusFilter || undefined);
      setEvents(rows);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load outbox events.");
    } finally {
      setLoading(false);
    }
  }, [statusFilter]);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const rows = await listOutboxEvents(statusFilter || undefined);
        if (cancelled) return;
        setEvents(rows);
        setError(null);
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof ApiError ? err.message : "Failed to load outbox events.");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [statusFilter]);

  async function handleProcessQueue() {
    if (processing) return;
    setProcessing(true);
    setError(null);
    setBanner(null);
    try {
      const stats = await processOutboxEvents();
      setBanner(
        `Processed ${stats.processed} outbox events (${stats.succeeded} succeeded, ${stats.failed} failed, ${stats.dead_lettered} dead-lettered).`
      );
      await loadOutbox();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to process outbox queue.");
    } finally {
      setProcessing(false);
    }
  }

  async function handleRetry(eventId: number) {
    setRetryingId(eventId);
    setError(null);
    try {
      await retryOutboxEvent(eventId);
      setBanner(`Outbox event #${eventId} requeued as PENDING.`);
      await loadOutbox();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to retry event.");
    } finally {
      setRetryingId(null);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 border-b border-zinc-200 pb-5 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-950">
            Automation & Outbox Queue
          </h1>
          <p className="mt-1 text-sm text-zinc-500">
            Durable PostgreSQL transactional outbox, retry control, and n8n workflow architecture.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={processing}
            onClick={() => void handleProcessQueue()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-zinc-900 px-3.5 py-2 text-xs font-semibold text-white hover:bg-zinc-800 disabled:opacity-60"
          >
            {processing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
            Process Due Outbox Events
          </button>

          <a
            href={n8nUrl}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-200 bg-white px-3.5 py-2 text-xs font-medium text-zinc-700 hover:bg-zinc-50"
          >
            Open n8n Editor <ExternalLink className="h-3.5 w-3.5 text-zinc-400" />
          </a>
        </div>
      </div>

      {banner && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-800">
          {banner}
        </div>
      )}
      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700">
          {error}
        </div>
      )}

      {/* Outbox Queue Table */}
      <section className="overflow-hidden rounded-xl border border-zinc-200 bg-white shadow-2xs">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-zinc-100 px-5 py-4">
          <div>
            <h2 className="text-sm font-semibold text-zinc-950">PostgreSQL Outbox Queue</h2>
            <p className="text-xs text-zinc-500">
              Guarantees failed AI qualifications can be retried cleanly without data loss.
            </p>
          </div>

          <div className="flex items-center gap-2">
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-xs text-zinc-700"
            >
              <option value="">All Statuses</option>
              <option value="PENDING">PENDING</option>
              <option value="COMPLETED">COMPLETED</option>
              <option value="DEAD_LETTER">DEAD_LETTER</option>
            </select>
            <button
              type="button"
              onClick={() => void loadOutbox()}
              className="rounded-lg border border-zinc-200 bg-white p-1.5 text-zinc-600 hover:bg-zinc-50"
              aria-label="Refresh outbox"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            </button>
          </div>
        </div>

        {events.length === 0 ? (
          <div className="px-5 py-10 text-center text-xs text-zinc-500">
            No outbox events matching the current filter.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-zinc-100 bg-zinc-50/80 text-[11px] font-medium uppercase tracking-wider text-zinc-500">
                  <th className="px-5 py-3">Event</th>
                  <th className="px-4 py-3">Lead</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Attempts</th>
                  <th className="px-4 py-3">Last Error</th>
                  <th className="px-4 py-3">Created</th>
                  <th className="px-5 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-100">
                {events.map((ev) => (
                  <tr key={ev.id}>
                    <td className="px-5 py-3 font-mono text-[11px] font-medium text-zinc-900">
                      {ev.event_type}
                    </td>
                    <td className="px-4 py-3 font-mono text-zinc-600">
                      {ev.lead_id ? `#${ev.lead_id}` : "—"}
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                          ev.status === "COMPLETED"
                            ? "bg-emerald-50 text-emerald-700"
                            : ev.status === "DEAD_LETTER"
                              ? "bg-red-50 text-red-700"
                              : "bg-amber-50 text-amber-800"
                        }`}
                      >
                        {ev.status}
                      </span>
                    </td>
                    <td className="px-4 py-3 font-mono tabular-nums text-zinc-700">
                      {ev.attempts} / {ev.max_attempts}
                    </td>
                    <td className="max-w-xs truncate px-4 py-3 text-zinc-500">
                      {ev.last_error || "—"}
                    </td>
                    <td className="px-4 py-3 text-zinc-500">{formatDateTime(ev.created_at)}</td>
                    <td className="px-5 py-3 text-right">
                      {canRetry && ev.status !== "COMPLETED" && (
                        <button
                          type="button"
                          disabled={retryingId === ev.id}
                          onClick={() => void handleRetry(ev.id)}
                          className="inline-flex items-center gap-1 rounded border border-zinc-200 bg-white px-2.5 py-1 text-[11px] font-medium text-zinc-800 hover:bg-zinc-50"
                        >
                          <RotateCcw className="h-3 w-3" />
                          Retry
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Defined n8n Workflows */}
      <section className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <div className="rounded-xl border border-zinc-200 bg-white p-5 shadow-2xs">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-sm font-semibold text-zinc-950">
              <Workflow className="h-4 w-4 text-zinc-600" />
              LeadFlow AI (Main Intake)
            </div>
            <span className="rounded border border-zinc-200 bg-zinc-50 px-2 py-0.5 font-mono text-[11px] text-zinc-600">
              leadflow-ai-qualification.json
            </span>
          </div>
          <p className="mt-2 text-xs leading-relaxed text-zinc-600">
            Handles authenticated webhook intake, payload validation, idempotent lead creation via X-Internal-Service-Secret, Gemini qualification, HOT/WARM/COLD routing, and confirmation email delivery.
          </p>
        </div>

        <div className="rounded-xl border border-zinc-200 bg-white p-5 shadow-2xs">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-sm font-semibold text-zinc-950">
              <ShieldCheck className="h-4 w-4 text-emerald-600" />
              LEADFLOW AI — Error Handler
            </div>
            <span className="rounded border border-zinc-200 bg-zinc-50 px-2 py-0.5 font-mono text-[11px] text-zinc-600">
              leadflow-error-handler.json
            </span>
          </div>
          <p className="mt-2 text-xs leading-relaxed text-zinc-600">
            Captures failed n8n workflow executions without leaking secrets or personal data.
          </p>
        </div>
      </section>

      <section className="rounded-xl border border-zinc-200 bg-white p-5 shadow-2xs">
        <h2 className="text-sm font-semibold text-zinc-950">Execution Flow</h2>
        <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {PIPELINE_STEPS.map((item) => (
            <div key={item.step} className="rounded-lg border border-zinc-200 bg-zinc-50/70 p-4">
              <span className="font-mono text-[11px] font-semibold text-zinc-500">
                STEP {item.step}
              </span>
              <h3 className="mt-1.5 text-xs font-semibold text-zinc-950">{item.name}</h3>
              <p className="mt-1 text-xs leading-relaxed text-zinc-600">{item.detail}</p>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
