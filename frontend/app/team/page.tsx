"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Check, Copy, Loader2, Shield, UserPlus, UserX } from "lucide-react";
import { useAuth } from "@/components/AppShell";
import {
  ApiError,
  createTeamInvitation,
  deactivateMember,
  listTeamInvitations,
  listTeamMembers,
  updateMemberRole,
} from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { TeamInvite, TeamMember, UserRole } from "@/lib/types";

export default function TeamPage() {
  const { user } = useAuth();
  const isOwner = user?.role === "OWNER";
  const canManage = user?.role === "OWNER" || user?.role === "ADMIN";

  const [members, setMembers] = useState<TeamMember[]>([]);
  const [invites, setInvites] = useState<TeamInvite[]>([]);
  const [loading, setLoading] = useState(true);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<UserRole>("MEMBER");
  const [submitting, setSubmitting] = useState(false);
  const [latestToken, setLatestToken] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [banner, setBanner] = useState<string | null>(null);

  const loadTeam = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const m = await listTeamMembers();
      setMembers(m);
      if (canManage) {
        const inv = await listTeamInvitations();
        setInvites(inv);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load team directory.");
    } finally {
      setLoading(false);
    }
  }, [canManage]);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const m = await listTeamMembers();
        if (cancelled) return;
        setMembers(m);
        if (canManage) {
          const inv = await listTeamInvitations();
          if (!cancelled) setInvites(inv);
        }
        if (!cancelled) setError(null);
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof ApiError ? err.message : "Failed to load team directory.");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [canManage]);

  async function handleInvite(e: React.FormEvent) {
    e.preventDefault();
    if (!inviteEmail.trim() || submitting) return;
    setSubmitting(true);
    setError(null);
    setBanner(null);
    try {
      const created = await createTeamInvitation({
        email: inviteEmail.trim(),
        role: inviteRole,
      });
      setInviteEmail("");
      setLatestToken(created.invite_token ?? null);
      setBanner(`Invitation created for ${created.email}.`);
      await loadTeam();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create invitation.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleRoleChange(memberId: number, role: UserRole) {
    setError(null);
    try {
      await updateMemberRole(memberId, role);
      setBanner("Member role updated.");
      await loadTeam();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update role.");
    }
  }

  async function handleDeactivate(member: TeamMember) {
    setError(null);
    try {
      await deactivateMember(member.id);
      setBanner(`Deactivated ${member.full_name}.`);
      await loadTeam();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to deactivate member.");
    }
  }

  const origin = typeof window !== "undefined" ? window.location.origin : "http://localhost:3000";
  const inviteLink = latestToken ? `${origin}/accept-invite?token=${latestToken}` : null;

  return (
    <div className="space-y-6">
      <div className="border-b border-zinc-200 pb-5">
        <h1 className="text-xl font-semibold tracking-tight text-zinc-950">Team & Roles</h1>
        <p className="mt-1 text-sm text-zinc-500">
          Manage workspace members, invite sales reps, and enforce RBAC access levels.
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

      {inviteLink && (
        <div className="rounded-xl border border-zinc-200 bg-white p-4 shadow-2xs">
          <div className="text-xs font-semibold text-zinc-900">
            Share Single-Use Invitation Link
          </div>
          <p className="mt-0.5 text-[11px] text-zinc-500">
            Copy this onboarding URL and send it directly to your invited teammate.
          </p>
          <div className="mt-2.5 flex items-center gap-2 rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2">
            <code className="flex-1 truncate font-mono text-xs text-zinc-800">{inviteLink}</code>
            <button
              type="button"
              onClick={() => {
                void navigator.clipboard.writeText(inviteLink);
                setCopied(true);
                setTimeout(() => setCopied(false), 2000);
              }}
              className="inline-flex items-center gap-1 rounded border border-zinc-200 bg-white px-2.5 py-1 text-[11px] font-medium text-zinc-700 hover:bg-zinc-100"
            >
              {copied ? <Check className="h-3 w-3 text-emerald-600" /> : <Copy className="h-3 w-3" />}
              {copied ? "Copied" : "Copy"}
            </button>
          </div>
        </div>
      )}

      {canManage && (
        <section className="rounded-xl border border-zinc-200 bg-white p-5 shadow-2xs">
          <div className="flex items-center gap-2 border-b border-zinc-100 pb-3">
            <UserPlus className="h-4 w-4 text-zinc-500" />
            <h2 className="text-sm font-semibold text-zinc-950">Invite Teammate</h2>
          </div>

          <form onSubmit={handleInvite} className="mt-4 flex flex-col gap-3 sm:flex-row">
            <input
              type="email"
              required
              value={inviteEmail}
              onChange={(e) => setInviteEmail(e.target.value)}
              placeholder="teammate@agency.com"
              className="flex-1 rounded-lg border border-zinc-200 bg-white px-3 py-2 text-xs text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-900 focus:outline-none"
            />
            <select
              value={inviteRole}
              onChange={(e) => setInviteRole(e.target.value as UserRole)}
              className="rounded-lg border border-zinc-200 bg-white px-3 py-2 text-xs text-zinc-800"
            >
              <option value="MEMBER">MEMBER (Leads, Pipeline, Notes)</option>
              <option value="ADMIN">ADMIN (+ Team Invites, Integrations, Delete)</option>
              {isOwner && <option value="OWNER">OWNER (Full Workspace Control)</option>}
            </select>
            <button
              type="submit"
              disabled={submitting}
              className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-zinc-900 px-4 py-2 text-xs font-semibold text-white hover:bg-zinc-800 disabled:opacity-60"
            >
              {submitting && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              Send Invite
            </button>
          </form>
        </section>
      )}

      {/* Active Members */}
      <section className="overflow-hidden rounded-xl border border-zinc-200 bg-white shadow-2xs">
        <div className="border-b border-zinc-100 px-5 py-4">
          <h2 className="text-sm font-semibold text-zinc-950">Workspace Members</h2>
        </div>

        {loading && members.length === 0 ? (
          <div className="p-5 text-xs text-zinc-500">Loading team members...</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-zinc-100 bg-zinc-50/80 text-[11px] font-medium uppercase tracking-wider text-zinc-500">
                  <th className="px-5 py-3">Member</th>
                  <th className="px-4 py-3">Role</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Joined</th>
                  <th className="px-5 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-100">
                {members.map((m) => (
                  <tr key={m.id}>
                    <td className="px-5 py-3.5">
                      <div className="font-semibold text-zinc-900">{m.full_name}</div>
                      <div className="text-[11px] text-zinc-500">{m.email}</div>
                    </td>
                    <td className="px-4 py-3.5">
                      {isOwner && m.is_active ? (
                        <select
                          aria-label={`Role for ${m.full_name}`}
                          value={m.role}
                          onChange={(e) => void handleRoleChange(m.id, e.target.value as UserRole)}
                          className="rounded border border-zinc-200 bg-white px-2 py-1 text-xs font-medium text-zinc-800"
                        >
                          <option value="OWNER">OWNER</option>
                          <option value="ADMIN">ADMIN</option>
                          <option value="MEMBER">MEMBER</option>
                        </select>
                      ) : (
                        <span className="inline-flex items-center gap-1 rounded border border-zinc-200 bg-zinc-50 px-2 py-0.5 font-semibold text-zinc-700">
                          <Shield className="h-3 w-3 text-zinc-400" />
                          {m.role}
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3.5">
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                          m.is_active
                            ? "bg-emerald-50 text-emerald-700"
                            : "bg-zinc-100 text-zinc-500"
                        }`}
                      >
                        {m.is_active ? "ACTIVE" : "DEACTIVATED"}
                      </span>
                    </td>
                    <td className="px-4 py-3.5 text-zinc-500">{formatDateTime(m.created_at)}</td>
                    <td className="px-5 py-3.5 text-right">
                      {canManage && m.is_active && m.id !== user?.id && (
                        <button
                          type="button"
                          onClick={() => void handleDeactivate(m)}
                          className="inline-flex items-center gap-1 rounded-lg border border-zinc-200 bg-white px-2.5 py-1 text-[11px] font-medium text-zinc-600 hover:border-red-200 hover:bg-red-50 hover:text-red-700"
                        >
                          <UserX className="h-3 w-3" />
                          Deactivate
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

      {canManage && invites.length > 0 && (
        <section className="overflow-hidden rounded-xl border border-zinc-200 bg-white shadow-2xs">
          <div className="border-b border-zinc-100 px-5 py-4">
            <h2 className="text-sm font-semibold text-zinc-950">Invitation History</h2>
          </div>
          <div className="divide-y divide-zinc-100">
            {invites.map((inv) => (
              <div key={inv.id} className="flex items-center justify-between px-5 py-3 text-xs">
                <div>
                  <span className="font-medium text-zinc-900">{inv.email}</span>
                  <span className="ml-2 rounded border border-zinc-200 bg-zinc-50 px-1.5 py-0.5 text-[10px] font-semibold text-zinc-700">
                    {inv.role}
                  </span>
                </div>
                <span className="text-[11px] text-zinc-500">
                  {inv.accepted_at
                    ? `Accepted ${formatDateTime(inv.accepted_at)}`
                    : `Expires ${formatDateTime(inv.expires_at)}`}
                </span>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
