"use client";

import React, { useEffect, useState } from "react";
import { Building2, CheckCircle2, CreditCard, ExternalLink, KeyRound, Loader2, Server, XCircle } from "lucide-react";
import { useAuth } from "@/components/AppShell";
import {
  API_BASE_URL,
  ApiError,
  changePassword,
  getHealthStatus,
  getWorkspace,
  updateWorkspace,
} from "@/lib/api";
import type { AgencyWorkspace, HealthStatus } from "@/lib/types";

const SCORING_WEIGHTS = [
  { factor: "Budget Clarity", maxPoints: 25, rule: "Explicit budget range or strong pricing clarity" },
  { factor: "Buying Intent", maxPoints: 25, rule: "Decision readiness vs early exploratory research" },
  { factor: "Urgency", maxPoints: 20, rule: "Target launch timeline and immediate priority" },
  { factor: "Requirement Clarity", maxPoints: 15, rule: "Specificity of project deliverables and scope" },
  { factor: "Buying Signals", maxPoints: 15, rule: "Concrete commercial cues extracted by Gemini" },
];

export default function SettingsPage() {
  const { user } = useAuth();
  const isOwner = user?.role === "OWNER";

  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);

  const [workspace, setWorkspace] = useState<AgencyWorkspace | null>(null);
  const [businessName, setBusinessName] = useState("");
  const [contactEmail, setContactEmail] = useState("");
  const [website, setWebsite] = useState("");
  const [timezone, setTimezone] = useState("Asia/Kolkata");
  const [defaultCurrency, setDefaultCurrency] = useState("INR");
  const [saving, setSaving] = useState(false);
  const [saveMessage, setSaveMessage] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);

  const [currentPw, setCurrentPw] = useState("");
  const [newPw, setNewPw] = useState("");
  const [changingPw, setChangingPw] = useState(false);
  const [pwMsg, setPwMsg] = useState<string | null>(null);
  const [pwErr, setPwErr] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    getHealthStatus()
      .then((res) => {
        if (!cancelled) {
          setHealth(res);
          setHealthError(null);
        }
      })
      .catch(() => {
        if (!cancelled) setHealthError("Unable to reach FastAPI health endpoint.");
      });

    getWorkspace()
      .then((ws) => {
        if (!cancelled) {
          setWorkspace(ws);
          setBusinessName(ws.name);
          setContactEmail(ws.contact_email ?? "");
          setWebsite(ws.website ?? "");
          setTimezone(ws.timezone || "Asia/Kolkata");
          setDefaultCurrency(ws.default_currency || "INR");
        }
      })
      .catch(() => {
        if (!cancelled) setSaveError("Unable to load workspace settings from backend.");
      });

    return () => {
      cancelled = true;
    };
  }, []);

  async function handleSaveWorkspace(e: React.FormEvent) {
    e.preventDefault();
    if (saving || !isOwner) return;
    setSaving(true);
    setSaveError(null);
    setSaveMessage(null);
    try {
      const updated = await updateWorkspace({
        name: businessName.trim(),
        contact_email: contactEmail.trim() || null,
        website: website.trim() || null,
        timezone: timezone.trim() || "Asia/Kolkata",
        default_currency: defaultCurrency.trim() || "INR",
      });
      setWorkspace(updated);
      setSaveMessage("Workspace profile saved to PostgreSQL.");
    } catch (err) {
      setSaveError(
        err instanceof ApiError ? err.message : "Failed to save workspace settings."
      );
    } finally {
      setSaving(false);
    }
  }

  async function handleChangePassword(e: React.FormEvent) {
    e.preventDefault();
    if (changingPw) return;
    if (newPw.length < 8) {
      setPwErr("New password must be at least 8 characters.");
      return;
    }
    setChangingPw(true);
    setPwErr(null);
    setPwMsg(null);
    try {
      const res = await changePassword({
        current_password: currentPw,
        new_password: newPw,
      });
      setCurrentPw("");
      setNewPw("");
      setPwMsg(res.detail);
    } catch (err) {
      setPwErr(err instanceof ApiError ? err.message : "Failed to update password.");
    } finally {
      setChangingPw(false);
    }
  }

  const inputClass =
    "w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-xs text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-900 focus:outline-none disabled:bg-zinc-50 disabled:text-zinc-500";

  return (
    <div className="space-y-6">
      <div className="border-b border-zinc-200 pb-5">
        <h1 className="text-xl font-semibold tracking-tight text-zinc-950">
          Workspace, Security & Plan Settings
        </h1>
        <p className="mt-1 text-sm text-zinc-500">
          Agency profile, password management, subscription plan limits, and scoring weights.
        </p>
      </div>

      <section className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* Workspace Profile */}
        <div className="rounded-xl border border-zinc-200 bg-white p-5 shadow-2xs">
          <div className="flex items-center justify-between border-b border-zinc-100 pb-3.5">
            <div className="flex items-center gap-2">
              <Building2 className="h-4 w-4 text-zinc-500" />
              <h2 className="text-sm font-semibold text-zinc-950">Agency Workspace Profile</h2>
            </div>
            <span className="rounded border border-zinc-200 bg-zinc-50 px-2 py-0.5 font-mono text-[11px] text-zinc-600">
              slug: {workspace?.slug ?? "—"}
            </span>
          </div>

          <form onSubmit={handleSaveWorkspace} className="mt-4 space-y-4">
            {saveError && (
              <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
                {saveError}
              </div>
            )}
            {saveMessage && (
              <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-800">
                {saveMessage}
              </div>
            )}

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1.5 block text-xs font-medium text-zinc-700">
                  Business Name
                </label>
                <input
                  type="text"
                  required
                  disabled={!isOwner}
                  value={businessName}
                  onChange={(e) => setBusinessName(e.target.value)}
                  className={inputClass}
                />
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-medium text-zinc-700">
                  Notification Email
                </label>
                <input
                  type="email"
                  disabled={!isOwner}
                  value={contactEmail}
                  onChange={(e) => setContactEmail(e.target.value)}
                  className={inputClass}
                />
              </div>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div>
                <label className="mb-1.5 block text-xs font-medium text-zinc-700">Website</label>
                <input
                  type="text"
                  disabled={!isOwner}
                  value={website}
                  onChange={(e) => setWebsite(e.target.value)}
                  placeholder="https://agency.com"
                  className={inputClass}
                />
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-medium text-zinc-700">Timezone</label>
                <input
                  type="text"
                  disabled={!isOwner}
                  value={timezone}
                  onChange={(e) => setTimezone(e.target.value)}
                  className={inputClass}
                />
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-medium text-zinc-700">Currency</label>
                <select
                  disabled={!isOwner}
                  value={defaultCurrency}
                  onChange={(e) => setDefaultCurrency(e.target.value)}
                  className={inputClass}
                >
                  <option value="INR">INR</option>
                  <option value="USD">USD</option>
                  <option value="EUR">EUR</option>
                  <option value="GBP">GBP</option>
                </select>
              </div>
            </div>

            {isOwner ? (
              <button
                type="submit"
                disabled={saving}
                className="inline-flex items-center gap-2 rounded-lg bg-zinc-900 px-4 py-2 text-xs font-semibold text-white hover:bg-zinc-800 disabled:opacity-60"
              >
                {saving && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                Save Workspace Profile
              </button>
            ) : (
              <p className="text-[11px] text-zinc-500">
                Only workspace OWNER users can edit agency profile settings.
              </p>
            )}
          </form>
        </div>

        {/* Password Security */}
        <div className="rounded-xl border border-zinc-200 bg-white p-5 shadow-2xs">
          <div className="flex items-center gap-2 border-b border-zinc-100 pb-3.5">
            <KeyRound className="h-4 w-4 text-zinc-500" />
            <h2 className="text-sm font-semibold text-zinc-950">Account Password</h2>
          </div>

          <form onSubmit={handleChangePassword} className="mt-4 space-y-4">
            {pwErr && (
              <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
                {pwErr}
              </div>
            )}
            {pwMsg && (
              <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-800">
                {pwMsg}
              </div>
            )}
            <div>
              <label className="mb-1.5 block text-xs font-medium text-zinc-700">
                Current Password
              </label>
              <input
                type="password"
                required
                value={currentPw}
                onChange={(e) => setCurrentPw(e.target.value)}
                className={inputClass}
              />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-zinc-700">
                New Password (min 8 chars)
              </label>
              <input
                type="password"
                required
                minLength={8}
                value={newPw}
                onChange={(e) => setNewPw(e.target.value)}
                className={inputClass}
              />
            </div>
            <button
              type="submit"
              disabled={changingPw}
              className="inline-flex items-center gap-2 rounded-lg bg-zinc-900 px-4 py-2 text-xs font-semibold text-white hover:bg-zinc-800 disabled:opacity-60"
            >
              {changingPw && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              Change Password
            </button>
          </form>
        </div>
      </section>

      {/* Plan Foundation + Backend Connectivity */}
      <section className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-zinc-200 bg-white p-5 shadow-2xs">
          <div className="flex items-center justify-between border-b border-zinc-100 pb-3.5">
            <div className="flex items-center gap-2">
              <CreditCard className="h-4 w-4 text-zinc-500" />
              <h2 className="text-sm font-semibold text-zinc-950">Subscription Plan Foundation</h2>
            </div>
            <span className="rounded-full border border-zinc-200 bg-zinc-50 px-2.5 py-0.5 text-[10px] font-semibold text-zinc-700">
              {workspace?.subscription?.plan_tier ?? "FREE"}
            </span>
          </div>

          <div className="mt-4 space-y-2.5 text-xs text-zinc-600">
            <Row
              label="Billing Enforcement"
              value={
                workspace?.subscription?.enforcement_enabled
                  ? "Enabled"
                  : "Disabled (Development Mode)"
              }
            />
            <Row label="Billing Status" value={workspace?.subscription?.billing_status ?? "BILLING_DISABLED"} />
            <Row label="Plan Lead Quota" value={`${workspace?.subscription?.lead_limit ?? 250} leads`} />
            <Row label="Team Seat Quota" value={`${workspace?.subscription?.member_limit ?? 5} members`} />
          </div>
        </div>

        <div className="rounded-xl border border-zinc-200 bg-white p-5 shadow-2xs">
          <div className="flex items-center gap-2 border-b border-zinc-100 pb-3.5">
            <Server className="h-4 w-4 text-zinc-500" />
            <h2 className="text-sm font-semibold text-zinc-950">FastAPI Service Health</h2>
          </div>

          <div className="mt-4 space-y-3 text-xs">
            <div className="flex items-center justify-between">
              <span className="text-zinc-500">Status</span>
              {health ? (
                <span className="inline-flex items-center gap-1.5 font-medium text-emerald-700">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  {health.status} (v{health.version})
                </span>
              ) : healthError ? (
                <span className="inline-flex items-center gap-1.5 font-medium text-red-700">
                  <XCircle className="h-3.5 w-3.5" />
                  Offline
                </span>
              ) : (
                <span className="text-zinc-500">Checking...</span>
              )}
            </div>
            <Row label="Service" value={health?.service ?? "leadflow-backend"} />
            <div className="pt-1">
              <a
                href={`${API_BASE_URL}/docs`}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1.5 text-xs font-medium text-zinc-800 hover:underline"
              >
                Open Swagger OpenAPI Docs <ExternalLink className="h-3 w-3" />
              </a>
            </div>
          </div>
        </div>
      </section>

      {/* Deterministic Scoring Breakdown */}
      <section className="rounded-xl border border-zinc-200 bg-white p-5 shadow-2xs">
        <div className="border-b border-zinc-100 pb-3.5">
          <h2 className="text-sm font-semibold text-zinc-950">
            Deterministic Python Scoring Matrix
          </h2>
          <p className="mt-0.5 text-xs text-zinc-500">
            Gemini extracts structured attributes; Python calculates the 0–100 score deterministically.
          </p>
        </div>

        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-zinc-100 text-[11px] font-medium uppercase tracking-wider text-zinc-500">
                <th className="py-2.5">Criterion</th>
                <th className="py-2.5">Weight</th>
                <th className="py-2.5">Evaluation Rule</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-100">
              {SCORING_WEIGHTS.map((row) => (
                <tr key={row.factor}>
                  <td className="py-3 font-medium text-zinc-900">{row.factor}</td>
                  <td className="py-3 font-mono font-semibold text-zinc-800">{row.maxPoints} pts</td>
                  <td className="py-3 text-zinc-600">{row.rule}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between border-b border-zinc-100 py-1.5 last:border-b-0">
      <span className="text-zinc-500">{label}</span>
      <span className="font-mono text-zinc-900">{value}</span>
    </div>
  );
}
