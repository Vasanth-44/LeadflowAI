"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Check, Code2, Copy, ExternalLink, Globe, Mail, MessageSquare, Webhook } from "lucide-react";
import { useAuth } from "@/components/AppShell";
import { API_BASE_URL, ApiError, listLeadSources } from "@/lib/api";
import type { LeadSourceItem } from "@/lib/types";

export default function LeadSourcesPage() {
  const { user } = useAuth();
  const [sources, setSources] = useState<LeadSourceItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  const origin =
    typeof window !== "undefined"
      ? window.location.origin
      : (process.env.NEXT_PUBLIC_APP_URL || "https://leadflow-ai-ten-blond.vercel.app").replace(/\/$/, "");
  const activeSlug = user?.agency_slug || "leadflow";
  const slugQuery = `?agency=${encodeURIComponent(activeSlug)}`;
  const hostedFormUrl =
    process.env.NEXT_PUBLIC_HOSTED_FORM_URL && (!user?.agency_slug || user.agency_slug === "leadflow")
      ? process.env.NEXT_PUBLIC_HOSTED_FORM_URL
      : `${origin}/submit-inquiry${slugQuery}`;
  const embedUrl = `${origin}/embed/inquiry${slugQuery}`;
  const embedSnippet = `<iframe src="${embedUrl}" title="Project Inquiry Form" width="100%" height="780" style="border:0;border-radius:12px;"></iframe>`;
  const intakeEndpoint = `${API_BASE_URL}/api/v1/intake`;

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const items = await listLeadSources();
        if (cancelled) return;
        setSources(items);
        setError(null);
      } catch (err) {
        if (cancelled) return;
        setError(
          err instanceof ApiError ? err.message : "Failed to load lead sources from FastAPI."
        );
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  async function copyText(key: string, value: string) {
    try {
      await navigator.clipboard.writeText(value);
      setCopiedKey(key);
      setTimeout(() => setCopiedKey(null), 2000);
    } catch {
      // Ignore clipboard failure
    }
  }

  return (
    <div className="space-y-6">
      <div className="border-b border-zinc-200 pb-5">
        <h1 className="text-xl font-semibold tracking-tight text-zinc-950">
          Lead Sources & Capture Channels
        </h1>
        <p className="mt-1 text-sm text-zinc-500">
          Hosted public form, embeddable iframe snippet, external intake endpoint, and channel registry.
        </p>
      </div>

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700">
          {error}
        </div>
      )}

      <section className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <div className="rounded-xl border border-zinc-200 bg-white p-5 shadow-2xs">
          <div className="flex items-start justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-emerald-200 bg-emerald-50 text-emerald-700">
                <Globe className="h-4 w-4" />
              </div>
              <div>
                <h2 className="text-sm font-semibold text-zinc-950">Hosted Inquiry Form</h2>
                <p className="text-xs text-zinc-500">Scoped to /{user?.agency_slug}</p>
              </div>
            </div>
            <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 text-[10px] font-semibold text-emerald-700">
              ACTIVE
            </span>
          </div>

          <p className="mt-3 text-xs leading-relaxed text-zinc-600">
            Share this public URL with prospective customers. Leads enter your PostgreSQL workspace directly and queue AI qualification.
          </p>

          <div className="mt-4 flex items-center gap-2 rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2">
            <code className="flex-1 truncate font-mono text-xs text-zinc-800">
              {hostedFormUrl}
            </code>
            <button
              type="button"
              onClick={() => void copyText("hosted", hostedFormUrl)}
              className="inline-flex items-center gap-1 rounded border border-zinc-200 bg-white px-2.5 py-1 text-[11px] font-medium text-zinc-700 hover:bg-zinc-100"
            >
              {copiedKey === "hosted" ? <Check className="h-3 w-3 text-emerald-600" /> : <Copy className="h-3 w-3" />}
              {copiedKey === "hosted" ? "Copied" : "Copy"}
            </button>
          </div>

          <div className="mt-4 flex items-center gap-3">
            <Link
              href={slugQuery ? `/submit-inquiry${slugQuery}` : "/submit-inquiry"}
              target="_blank"
              className="inline-flex items-center gap-1.5 rounded-lg bg-zinc-900 px-3.5 py-2 text-xs font-semibold text-white hover:bg-zinc-800"
            >
              Open Public Form <ExternalLink className="h-3.5 w-3.5" />
            </Link>
          </div>
        </div>

        <div className="rounded-xl border border-zinc-200 bg-white p-5 shadow-2xs">
          <div className="flex items-start justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-zinc-200 bg-zinc-50 text-zinc-700">
                <Code2 className="h-4 w-4" />
              </div>
              <div>
                <h2 className="text-sm font-semibold text-zinc-950">Website Embed Snippet</h2>
                <p className="text-xs text-zinc-500">Drop-in iframe for existing sites</p>
              </div>
            </div>
            <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 text-[10px] font-semibold text-emerald-700">
              ACTIVE
            </span>
          </div>

          <pre className="mt-4 overflow-x-auto rounded-lg border border-zinc-200 bg-zinc-50 p-3 font-mono text-[11px] text-zinc-800">
            {embedSnippet}
          </pre>

          <div className="mt-3 flex items-center gap-3">
            <button
              type="button"
              onClick={() => void copyText("embed", embedSnippet)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-200 bg-white px-3 py-1.5 text-xs font-medium text-zinc-800 hover:bg-zinc-50"
            >
              {copiedKey === "embed" ? <Check className="h-3.5 w-3.5 text-emerald-600" /> : <Copy className="h-3.5 w-3.5" />}
              {copiedKey === "embed" ? "Copied Snippet" : "Copy Embed Code"}
            </button>
            <Link
              href={slugQuery ? `/embed/inquiry${slugQuery}` : "/embed/inquiry"}
              target="_blank"
              className="inline-flex items-center gap-1 text-xs font-medium text-zinc-600 hover:text-zinc-950"
            >
              Preview Embed <ExternalLink className="h-3 w-3" />
            </Link>
          </div>
        </div>
      </section>

      <section className="rounded-xl border border-zinc-200 bg-white p-5 shadow-2xs">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-zinc-200 bg-zinc-50 text-zinc-700">
              <Webhook className="h-4 w-4" />
            </div>
            <div>
              <h2 className="text-sm font-semibold text-zinc-950">Website Webhook API</h2>
              <p className="text-xs text-zinc-500">
                Requires <code className="font-mono text-zinc-800">X-Intake-Secret</code> header
              </p>
            </div>
          </div>
        </div>

        <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
          <div className="flex items-center gap-2 rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2">
            <span className="rounded bg-zinc-200 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-zinc-800">
              POST
            </span>
            <code className="flex-1 truncate font-mono text-xs text-zinc-800">
              {intakeEndpoint}
            </code>
          </div>
          <pre className="overflow-x-auto rounded-lg border border-zinc-200 bg-zinc-50 p-3 font-mono text-[11px] text-zinc-700">
{`{
  "name": "Priya Nair",
  "email": "priya@acme.io",
  "source": "website_webhook",
  "agency_slug": "${user?.agency_slug || "default"}",
  "requirement": "Need CRM workflow automation"
}`}
          </pre>
        </div>
      </section>

      <section className="rounded-xl border border-zinc-200 bg-white p-5 shadow-2xs">
        <h2 className="text-sm font-semibold text-zinc-950">Workspace Channel Registry</h2>
        <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {loading ? (
            <div className="col-span-full text-xs text-zinc-500">Loading sources...</div>
          ) : (
            sources.map((src) => {
              const Icon =
                src.source_key === "email"
                  ? Mail
                  : src.source_key === "telegram"
                    ? MessageSquare
                    : src.source_type === "webhook"
                      ? Webhook
                      : Globe;
              return (
                <div key={src.id} className="rounded-lg border border-zinc-200 bg-zinc-50/70 p-4">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2 text-xs font-semibold text-zinc-950">
                      <Icon className="h-3.5 w-3.5 text-zinc-500" />
                      {src.name}
                    </div>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                        src.status === "ACTIVE"
                          ? "bg-emerald-50 text-emerald-700"
                          : "bg-amber-50 text-amber-800"
                      }`}
                    >
                      {src.status}
                    </span>
                  </div>
                  <div className="mt-1.5 font-mono text-[11px] text-zinc-500">
                    key: {src.source_key}
                  </div>
                </div>
              );
            })
          )}
        </div>
      </section>
    </div>
  );
}
