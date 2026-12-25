"use client";

import React, { useCallback, useEffect, useState } from "react";
import { RefreshCw, ShieldAlert } from "lucide-react";
import { useAuth } from "@/components/AppShell";
import { ApiError, listAuditLogs } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { AuditLogItem } from "@/lib/types";

export default function AuditLogsPage() {
  const { user } = useAuth();
  const canView = user?.role === "OWNER" || user?.role === "ADMIN";

  const [logs, setLogs] = useState<AuditLogItem[]>([]);
  const [actionFilter, setActionFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadLogs = useCallback(async () => {
    if (!canView) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const data = await listAuditLogs(actionFilter || undefined);
      setLogs(data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load audit logs.");
    } finally {
      setLoading(false);
    }
  }, [canView, actionFilter]);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      if (!canView) {
        await Promise.resolve();
        if (!cancelled) setLoading(false);
        return;
      }
      try {
        const data = await listAuditLogs(actionFilter || undefined);
        if (cancelled) return;
        setLogs(data);
        setError(null);
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof ApiError ? err.message : "Failed to load audit logs.");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [canView, actionFilter]);

  if (!canView) {
    return (
      <div className="rounded-xl border border-amber-200 bg-amber-50 p-6 text-xs text-amber-900">
        Access restricted: Audit Logs are only accessible to workspace OWNER and ADMIN users.
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 border-b border-zinc-200 pb-5 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-950">Security & Audit Logs</h1>
          <p className="mt-1 text-sm text-zinc-500">
            Immutable record of logins, role changes, credential rotations, and lead events.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <select
            value={actionFilter}
            onChange={(e) => setActionFilter(e.target.value)}
            className="rounded-lg border border-zinc-200 bg-white px-2.5 py-2 text-xs text-zinc-700"
          >
            <option value="">All Events</option>
            <option value="WORKSPACE_CREATED">WORKSPACE_CREATED</option>
            <option value="WORKSPACE_UPDATED">WORKSPACE_UPDATED</option>
            <option value="LOGIN_SUCCESS">LOGIN_SUCCESS</option>
            <option value="LOGIN_FAILED">LOGIN_FAILED</option>
            <option value="TEAM_INVITED">TEAM_INVITED</option>
            <option value="ROLE_CHANGED">ROLE_CHANGED</option>
            <option value="MEMBER_DEACTIVATED">MEMBER_DEACTIVATED</option>
            <option value="CREDENTIAL_ROTATED">CREDENTIAL_ROTATED</option>
            <option value="LEAD_CREATED">LEAD_CREATED</option>
            <option value="LEAD_DELETED">LEAD_DELETED</option>
          </select>

          <button
            type="button"
            onClick={() => void loadLogs()}
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-lg border border-zinc-200 bg-white px-3 py-2 text-xs font-medium text-zinc-700 hover:bg-zinc-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700">
          {error}
        </div>
      )}

      <div className="overflow-hidden rounded-xl border border-zinc-200 bg-white shadow-2xs">
        {logs.length === 0 ? (
          <div className="px-6 py-12 text-center text-xs text-zinc-500">
            <ShieldAlert className="mx-auto mb-2 h-6 w-6 text-zinc-300" />
            No audit logs match the selected filter.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-zinc-100 bg-zinc-50/80 text-[11px] font-medium uppercase tracking-wider text-zinc-500">
                  <th className="px-5 py-3">Timestamp</th>
                  <th className="px-4 py-3">Action</th>
                  <th className="px-4 py-3">Resource</th>
                  <th className="px-4 py-3">User ID</th>
                  <th className="px-4 py-3">IP Address</th>
                  <th className="px-5 py-3">Sanitized Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-100">
                {logs.map((log) => (
                  <tr key={log.id} className="hover:bg-zinc-50/70">
                    <td className="px-5 py-3 text-zinc-500">{formatDateTime(log.created_at)}</td>
                    <td className="px-4 py-3">
                      <span className="rounded border border-zinc-200 bg-zinc-50 px-2 py-0.5 font-mono text-[10px] font-semibold text-zinc-800">
                        {log.action}
                      </span>
                    </td>
                    <td className="px-4 py-3 font-mono text-[11px] text-zinc-700">
                      {log.resource_type}
                      {log.resource_id ? `#${log.resource_id}` : ""}
                    </td>
                    <td className="px-4 py-3 font-mono text-zinc-600">
                      {log.user_id ?? "system"}
                    </td>
                    <td className="px-4 py-3 font-mono text-[11px] text-zinc-500">
                      {log.ip_address || "—"}
                    </td>
                    <td className="max-w-sm truncate px-5 py-3 font-mono text-[11px] text-zinc-600">
                      {JSON.stringify(log.details)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
