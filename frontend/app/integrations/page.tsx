"use client";

import React, { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Loader2, Plug, ShieldCheck, Unplug } from "lucide-react";
import { useAuth } from "@/components/AppShell";
import {
  ApiError,
  disconnectIntegration,
  listIntegrations,
  updateIntegration,
  verifyIntegration,
} from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { IntegrationItem } from "@/lib/types";

export default function IntegrationsPage() {
  const { user } = useAuth();
  const canEdit = user?.role === "OWNER" || user?.role === "ADMIN";

  const [items, setItems] = useState<IntegrationItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [editingProvider, setEditingProvider] = useState<string | null>(null);
  const [metaJson, setMetaJson] = useState("{}");
  const [secretKeyName, setSecretKeyName] = useState("api_secret");
  const [secretValue, setSecretValue] = useState("");
  const [busyProvider, setBusyProvider] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [banner, setBanner] = useState<string | null>(null);

  const loadIntegrations = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await listIntegrations();
      setItems(data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load integrations.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const data = await listIntegrations();
        if (cancelled) return;
        setItems(data);
        setError(null);
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof ApiError ? err.message : "Failed to load integrations.");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  function openEditor(item: IntegrationItem) {
    setEditingProvider(item.provider);
    setMetaJson(JSON.stringify(item.config_metadata || {}, null, 2));
    setSecretKeyName(item.provider === "telegram" ? "bot_token" : item.provider === "smtp" ? "password" : "api_secret");
    setSecretValue("");
  }

  async function handleSave(e: React.FormEvent, provider: string) {
    e.preventDefault();
    setBusyProvider(provider);
    setError(null);
    setBanner(null);
    try {
      const parsedMeta = JSON.parse(metaJson || "{}") as Record<string, unknown>;
      const credentials = secretValue.trim() ? { [secretKeyName]: secretValue.trim() } : undefined;
      await updateIntegration(provider, {
        config_metadata: parsedMeta,
        credentials,
      });
      setEditingProvider(null);
      setSecretValue("");
      setBanner(`Saved ${provider} integration configuration (credentials encrypted with Fernet).`);
      await loadIntegrations();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Invalid JSON metadata or save error.");
    } finally {
      setBusyProvider(null);
    }
  }

  async function handleVerify(provider: string) {
    setBusyProvider(provider);
    setError(null);
    try {
      const res = await verifyIntegration(provider);
      setBanner(`Verified ${res.display_name}: ${res.status}`);
      await loadIntegrations();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Verification failed.");
    } finally {
      setBusyProvider(null);
    }
  }

  async function handleDisconnect(provider: string) {
    setBusyProvider(provider);
    setError(null);
    try {
      await disconnectIntegration(provider);
      setBanner(`Disconnected ${provider} and purged encrypted credentials.`);
      await loadIntegrations();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to disconnect.");
    } finally {
      setBusyProvider(null);
    }
  }

  return (
    <div className="space-y-6">
      <div className="border-b border-zinc-200 pb-5">
        <h1 className="text-xl font-semibold tracking-tight text-zinc-950">
          External Lead & Channel Integrations
        </h1>
        <p className="mt-1 text-sm text-zinc-500">
          Configure encrypted SMTP, Telegram alerts, WordPress/Webhook secrets, and inspect planned channels.
        </p>
      </div>

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700">
          {error}
        </div>
      )}
      {banner && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-800">
          {banner}
        </div>
      )}

      {loading && items.length === 0 ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <div className="h-36 animate-pulse rounded-xl bg-zinc-200" />
          <div className="h-36 animate-pulse rounded-xl bg-zinc-200" />
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {items.map((item) => {
            const isEditing = editingProvider === item.provider;
            const isPlanned = item.status === "PLANNED";
            return (
              <div key={item.id} className="rounded-xl border border-zinc-200 bg-white p-5 shadow-2xs">
                <div className="flex items-start justify-between gap-3">
                  <div className="flex items-center gap-2.5">
                    <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-zinc-200 bg-zinc-50 text-zinc-700">
                      <Plug className="h-4 w-4" />
                    </div>
                    <div>
                      <h2 className="text-sm font-semibold text-zinc-950">{item.display_name}</h2>
                      <div className="font-mono text-[11px] text-zinc-500">{item.provider}</div>
                    </div>
                  </div>

                  <span
                    className={`rounded-full px-2.5 py-0.5 text-[10px] font-semibold ${
                      item.status === "CONNECTED"
                        ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                        : item.status === "ERROR"
                          ? "bg-red-50 text-red-700 border border-red-200"
                          : isPlanned
                            ? "bg-amber-50 text-amber-800 border border-amber-200"
                            : "bg-zinc-100 text-zinc-600 border border-zinc-200"
                    }`}
                  >
                    {item.status}
                  </span>
                </div>

                <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-zinc-500">
                  <span>
                    Credentials:{" "}
                    <strong className="text-zinc-800">
                      {item.has_credentials ? "Encrypted & Stored" : "None"}
                    </strong>
                  </span>
                  {item.last_sync_at && (
                    <span>Last verified: {formatDateTime(item.last_sync_at)}</span>
                  )}
                </div>
                {item.last_error && (
                  <div className="mt-2 rounded-lg border border-red-200 bg-red-50 px-2.5 py-1.5 text-[11px] text-red-700">
                    {item.last_error}
                  </div>
                )}

                {isEditing ? (
                  <form onSubmit={(e) => void handleSave(e, item.provider)} className="mt-4 space-y-3 border-t border-zinc-100 pt-4">
                    <div>
                      <label className="mb-1 block text-[11px] font-medium text-zinc-700">
                        Config Metadata (JSON)
                      </label>
                      <textarea
                        rows={3}
                        value={metaJson}
                        onChange={(e) => setMetaJson(e.target.value)}
                        className="w-full rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2 font-mono text-[11px] text-zinc-900"
                      />
                    </div>
                    <div className="grid grid-cols-2 gap-2">
                      <div>
                        <label className="mb-1 block text-[11px] font-medium text-zinc-700">
                          Secret Key
                        </label>
                        <input
                          type="text"
                          value={secretKeyName}
                          onChange={(e) => setSecretKeyName(e.target.value)}
                          className="w-full rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 font-mono text-xs text-zinc-900"
                        />
                      </div>
                      <div>
                        <label className="mb-1 block text-[11px] font-medium text-zinc-700">
                          Secret Value (encrypted)
                        </label>
                        <input
                          type="password"
                          value={secretValue}
                          onChange={(e) => setSecretValue(e.target.value)}
                          placeholder="Leave blank to keep existing"
                          className="w-full rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-xs text-zinc-900"
                        />
                      </div>
                    </div>
                    <div className="flex justify-end gap-2">
                      <button
                        type="button"
                        onClick={() => setEditingProvider(null)}
                        className="rounded-lg border border-zinc-200 bg-white px-3 py-1.5 text-xs font-medium text-zinc-700"
                      >
                        Cancel
                      </button>
                      <button
                        type="submit"
                        disabled={busyProvider === item.provider}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-zinc-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-zinc-800"
                      >
                        {busyProvider === item.provider && <Loader2 className="h-3 w-3 animate-spin" />}
                        Save Encrypted Config
                      </button>
                    </div>
                  </form>
                ) : (
                  <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-zinc-100 pt-3">
                    {canEdit && !isPlanned ? (
                      <>
                        <button
                          type="button"
                          onClick={() => openEditor(item)}
                          className="rounded-lg border border-zinc-200 bg-white px-3 py-1.5 text-xs font-medium text-zinc-800 hover:bg-zinc-50"
                        >
                          Configure
                        </button>
                        <button
                          type="button"
                          disabled={busyProvider === item.provider}
                          onClick={() => void handleVerify(item.provider)}
                          className="inline-flex items-center gap-1 rounded-lg border border-zinc-200 bg-white px-3 py-1.5 text-xs font-medium text-zinc-700 hover:bg-zinc-50"
                        >
                          <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
                          Verify
                        </button>
                        {item.status === "CONNECTED" && (
                          <button
                            type="button"
                            disabled={busyProvider === item.provider}
                            onClick={() => void handleDisconnect(item.provider)}
                            className="inline-flex items-center gap-1 rounded-lg border border-zinc-200 bg-white px-3 py-1.5 text-xs font-medium text-red-600 hover:bg-red-50"
                          >
                            <Unplug className="h-3.5 w-3.5" />
                            Disconnect
                          </button>
                        )}
                      </>
                    ) : isPlanned ? (
                      <span className="inline-flex items-center gap-1 text-[11px] text-zinc-500">
                        <CheckCircle2 className="h-3.5 w-3.5 text-zinc-400" />
                        Planned roadmap adapter
                      </span>
                    ) : (
                      <span className="text-[11px] text-zinc-500">
                        OWNER or ADMIN role required to modify credentials.
                      </span>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
