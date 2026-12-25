"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  Download,
  Plus,
  RefreshCw,
  Search,
  Trash2,
  X,
} from "lucide-react";
import { useAuth } from "@/components/AppShell";
import { PriorityBadge, SourceBadge, StatusBadge } from "@/components/Badges";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { CreateLeadModal } from "@/components/CreateLeadModal";
import {
  ApiError,
  deleteLead,
  listLeads,
  listTeamMembers,
  updateLead,
} from "@/lib/api";
import { formatCurrency, formatShortDate } from "@/lib/format";
import type { Lead, LeadStatus, TeamMember } from "@/lib/types";

const STATUS_OPTIONS: LeadStatus[] = [
  "NEW",
  "CONTACTED",
  "MEETING_SCHEDULED",
  "PROPOSAL_SENT",
  "NEGOTIATION",
  "WON",
  "LOST",
  "QUALIFIED",
  "CONVERTED",
  "DISQUALIFIED",
];
const PRIORITY_OPTIONS = ["HOT", "WARM", "COLD", "UNQUALIFIED"];
const SOURCE_OPTIONS = [
  "hosted_form",
  "embedded_form",
  "website_webhook",
  "website",
  "telegram",
  "email",
  "webhook",
];

export default function LeadsPage() {
  const { user } = useAuth();
  const canDelete = user?.role === "OWNER" || user?.role === "ADMIN";

  const [leads, setLeads] = useState<Lead[]>([]);
  const [members, setMembers] = useState<TeamMember[]>([]);
  const [total, setTotal] = useState(0);
  const [totalPages, setTotalPages] = useState(0);
  const [page, setPage] = useState(1);
  const pageSize = 15;

  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");
  const [priorityFilter, setPriorityFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [sourceFilter, setSourceFilter] = useState("");
  const [ownerFilter, setOwnerFilter] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [banner, setBanner] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);

  const [updatingId, setUpdatingId] = useState<number | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Lead | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [refreshTick, setRefreshTick] = useState(0);

  const triggerRefresh = useCallback(() => {
    setLoading(true);
    setError(null);
    setRefreshTick((t) => t + 1);
  }, []);

  useEffect(() => {
    listTeamMembers().then(setMembers).catch(() => {});
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const data = await listLeads({
          page,
          page_size: pageSize,
          status: statusFilter || undefined,
          source: sourceFilter || undefined,
          priority: priorityFilter || undefined,
          search: search || undefined,
          assigned_to_user_id: ownerFilter !== "" ? Number(ownerFilter) : undefined,
          date_from: dateFrom || undefined,
          date_to: dateTo || undefined,
        });
        if (cancelled) return;
        setError(null);
        setLeads(data.items);
        setTotal(data.total);
        setTotalPages(data.total_pages);
      } catch (err) {
        if (cancelled) return;
        setError(
          err instanceof ApiError ? err.message : "Failed to load leads from FastAPI."
        );
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [page, statusFilter, sourceFilter, priorityFilter, search, ownerFilter, dateFrom, dateTo, refreshTick]);

  function handleSearchSubmit(e: React.FormEvent) {
    e.preventDefault();
    setPage(1);
    setSearch(searchInput.trim());
  }

  function handleClearFilters() {
    setSearchInput("");
    setSearch("");
    setPriorityFilter("");
    setStatusFilter("");
    setSourceFilter("");
    setOwnerFilter("");
    setDateFrom("");
    setDateTo("");
    setPage(1);
  }

  async function handleStatusChange(lead: Lead, newStatus: LeadStatus) {
    if (lead.status === newStatus || updatingId === lead.id) return;
    setUpdatingId(lead.id);
    setError(null);
    try {
      const updated = await updateLead(lead.id, { status: newStatus });
      setLeads((prev) => prev.map((item) => (item.id === lead.id ? updated : item)));
      setBanner(`Updated "${lead.name}" stage to ${newStatus}.`);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Failed to update lead status."
      );
    } finally {
      setUpdatingId(null);
    }
  }

  async function handleConfirmDelete() {
    if (!deleteTarget || deleting) return;
    setDeleting(true);
    setError(null);
    try {
      await deleteLead(deleteTarget.id);
      setBanner(`Deleted lead "${deleteTarget.name}".`);
      setDeleteTarget(null);
      triggerRefresh();
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Failed to delete lead."
      );
    } finally {
      setDeleting(false);
    }
  }

  const exportQs = new URLSearchParams();
  if (statusFilter) exportQs.set("status", statusFilter);
  if (sourceFilter) exportQs.set("source", sourceFilter);
  if (priorityFilter) exportQs.set("priority", priorityFilter);
  if (search) exportQs.set("search", search);
  if (ownerFilter !== "") exportQs.set("assigned_to_user_id", ownerFilter);
  if (dateFrom) exportQs.set("date_from", dateFrom);
  if (dateTo) exportQs.set("date_to", dateTo);
  const exportUrl = `/api/v1/leads/export${exportQs.toString() ? `?${exportQs.toString()}` : ""}`;

  const memberNameById = new Map(members.map((m) => [m.id, m.full_name]));
  const hasFilters = Boolean(
    search || priorityFilter || statusFilter || sourceFilter || ownerFilter !== "" || dateFrom || dateTo
  );

  const selectClass =
    "rounded-lg border border-zinc-200 bg-white px-2.5 py-2 text-xs text-zinc-700 focus:border-zinc-900 focus:outline-none";

  return (
    <div className="space-y-5">
      <div className="flex flex-col justify-between gap-4 border-b border-zinc-200 pb-5 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-950">Leads</h1>
          <p className="mt-1 text-sm text-zinc-500">
            Search, filter by owner/date/priority, update stages, and export CSV reports.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <a
            href={exportUrl}
            className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-200 bg-white px-3 py-2 text-xs font-medium text-zinc-700 hover:bg-zinc-50"
          >
            <Download className="h-3.5 w-3.5" />
            Export CSV
          </a>

          <button
            type="button"
            onClick={triggerRefresh}
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-lg border border-zinc-200 bg-white px-3 py-2 text-xs font-medium text-zinc-700 hover:bg-zinc-50 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>

          <button
            type="button"
            onClick={() => setModalOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-zinc-900 px-3.5 py-2 text-xs font-semibold text-white hover:bg-zinc-800"
          >
            <Plus className="h-3.5 w-3.5" />
            Create Lead
          </button>
        </div>
      </div>

      {/* Filter Bar */}
      <div className="rounded-xl border border-zinc-200 bg-white p-3.5 shadow-2xs">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center">
          <form onSubmit={handleSearchSubmit} className="relative flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-zinc-400" />
            <input
              type="text"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Search name, email, or company..."
              aria-label="Search leads"
              className="w-full rounded-lg border border-zinc-200 bg-white py-2 pl-9 pr-20 text-xs text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-900 focus:outline-none"
            />
            <button
              type="submit"
              className="absolute right-1.5 top-1/2 -translate-y-1/2 rounded-md bg-zinc-100 px-2.5 py-1 text-[11px] font-medium text-zinc-800 hover:bg-zinc-200"
            >
              Search
            </button>
          </form>

          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Filter by AI priority"
              value={priorityFilter}
              onChange={(e) => {
                setPriorityFilter(e.target.value);
                setPage(1);
              }}
              className={selectClass}
            >
              <option value="">All Priorities</option>
              {PRIORITY_OPTIONS.map((p) => (
                <option key={p} value={p}>{p}</option>
              ))}
            </select>

            <select
              aria-label="Filter by lifecycle status"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
              className={selectClass}
            >
              <option value="">All Stages</option>
              {STATUS_OPTIONS.map((s) => (
                <option key={s} value={s}>{s.replaceAll("_", " ")}</option>
              ))}
            </select>

            <select
              aria-label="Filter by lead source"
              value={sourceFilter}
              onChange={(e) => {
                setSourceFilter(e.target.value);
                setPage(1);
              }}
              className={selectClass}
            >
              <option value="">All Sources</option>
              {SOURCE_OPTIONS.map((src) => (
                <option key={src} value={src}>{src.replaceAll("_", " ")}</option>
              ))}
            </select>

            <select
              aria-label="Filter by owner"
              value={ownerFilter}
              onChange={(e) => {
                setOwnerFilter(e.target.value);
                setPage(1);
              }}
              className={selectClass}
            >
              <option value="">All Owners</option>
              <option value="0">Unassigned</option>
              {members.map((m) => (
                <option key={m.id} value={String(m.id)}>{m.full_name}</option>
              ))}
            </select>

            <input
              type="date"
              aria-label="From date"
              value={dateFrom}
              onChange={(e) => {
                setDateFrom(e.target.value);
                setPage(1);
              }}
              className={selectClass}
            />
            <input
              type="date"
              aria-label="To date"
              value={dateTo}
              onChange={(e) => {
                setDateTo(e.target.value);
                setPage(1);
              }}
              className={selectClass}
            />

            {hasFilters && (
              <button
                type="button"
                onClick={handleClearFilters}
                className="inline-flex items-center gap-1 rounded-lg border border-zinc-200 bg-zinc-50 px-2.5 py-2 text-xs text-zinc-600 hover:text-zinc-950"
              >
                <X className="h-3.5 w-3.5" />
                Clear
              </button>
            )}
          </div>
        </div>
      </div>

      {banner && (
        <div className="flex items-center justify-between rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-800">
          <span>{banner}</span>
          <button type="button" onClick={() => setBanner(null)} className="text-emerald-700 hover:text-emerald-950">
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700">
          {error}
        </div>
      )}

      {/* Leads Table */}
      <div className="overflow-hidden rounded-xl border border-zinc-200 bg-white shadow-2xs">
        {loading && leads.length === 0 ? (
          <div className="space-y-2 p-5">
            <div className="h-11 animate-pulse rounded-lg bg-zinc-100" />
            <div className="h-11 animate-pulse rounded-lg bg-zinc-100" />
            <div className="h-11 animate-pulse rounded-lg bg-zinc-100" />
          </div>
        ) : leads.length === 0 ? (
          <div className="px-6 py-14 text-center">
            <p className="text-sm font-semibold text-zinc-900">
              {hasFilters ? "No leads match the selected filters" : "No leads recorded yet"}
            </p>
            <p className="mt-1 text-xs text-zinc-500">
              {hasFilters
                ? "Adjust your search terms or clear active filters."
                : "Create a lead to begin scoring and managing your pipeline."}
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-zinc-100 bg-zinc-50/80 text-[11px] font-medium uppercase tracking-wider text-zinc-500">
                  <th className="px-5 py-3">Lead & Contact</th>
                  <th className="px-4 py-3">Source</th>
                  <th className="px-4 py-3">Owner</th>
                  <th className="px-4 py-3">Budget</th>
                  <th className="px-4 py-3">AI Priority</th>
                  <th className="px-4 py-3">Pipeline Stage</th>
                  <th className="px-4 py-3">Created</th>
                  <th className="px-5 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-100">
                {leads.map((lead) => (
                  <tr key={lead.id} className="hover:bg-zinc-50/70">
                    <td className="px-5 py-3.5">
                      <Link
                        href={`/leads/${lead.id}`}
                        className="font-semibold text-zinc-900 hover:underline"
                      >
                        {lead.name}
                      </Link>
                      <div className="mt-0.5 text-[11px] text-zinc-500">
                        {lead.company ? `${lead.company} · ` : ""}
                        {lead.email || lead.phone || "No contact info"}
                      </div>
                    </td>
                    <td className="px-4 py-3.5">
                      <SourceBadge source={lead.source} />
                    </td>
                    <td className="px-4 py-3.5 text-zinc-700">
                      {lead.assigned_to_user_id
                        ? memberNameById.get(lead.assigned_to_user_id) || `User #${lead.assigned_to_user_id}`
                        : <span className="text-zinc-400">Unassigned</span>}
                    </td>
                    <td className="px-4 py-3.5 font-mono tabular-nums text-zinc-700">
                      {formatCurrency(lead.budget)}
                    </td>
                    <td className="px-4 py-3.5">
                      <div className="flex items-center gap-2">
                        <PriorityBadge priority={lead.latest_qualification_status} />
                        {lead.latest_qualification_score !== null && (
                          <span className="font-mono text-[11px] font-semibold text-zinc-600 tabular-nums">
                            {lead.latest_qualification_score}
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="px-4 py-3.5">
                      <div className="flex items-center gap-2">
                        <StatusBadge status={lead.status} />
                        <select
                          aria-label={`Change status for ${lead.name}`}
                          disabled={updatingId === lead.id}
                          value={lead.status}
                          onChange={(e) =>
                            handleStatusChange(lead, e.target.value as LeadStatus)
                          }
                          className="rounded-md border border-zinc-200 bg-white px-1.5 py-1 text-[11px] text-zinc-600 hover:border-zinc-300 focus:border-zinc-900 focus:outline-none"
                        >
                          {STATUS_OPTIONS.map((opt) => (
                            <option key={opt} value={opt}>
                              {opt.replaceAll("_", " ")}
                            </option>
                          ))}
                        </select>
                      </div>
                    </td>
                    <td className="px-4 py-3.5 text-zinc-500">
                      {formatShortDate(lead.created_at)}
                    </td>
                    <td className="px-5 py-3.5">
                      <div className="flex items-center justify-end gap-2">
                        <Link
                          href={`/leads/${lead.id}`}
                          className="inline-flex items-center gap-1 rounded-md border border-zinc-200 bg-white px-2.5 py-1.5 text-[11px] font-medium text-zinc-700 hover:bg-zinc-100"
                        >
                          Details
                          <ArrowRight className="h-3 w-3" />
                        </Link>
                        {canDelete && (
                          <button
                            type="button"
                            onClick={() => setDeleteTarget(lead)}
                            aria-label={`Delete ${lead.name}`}
                            className="rounded-md border border-zinc-200 bg-white p-1.5 text-zinc-400 hover:border-red-200 hover:bg-red-50 hover:text-red-600"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {/* Pagination Footer */}
        <div className="flex flex-col items-center justify-between gap-3 border-t border-zinc-100 bg-zinc-50/50 px-5 py-3 text-xs text-zinc-500 sm:flex-row">
          <div>
            Showing <span className="font-semibold text-zinc-900">{leads.length}</span> of{" "}
            <span className="font-semibold text-zinc-900">{total}</span> leads
            {totalPages > 0 ? ` · Page ${page} of ${totalPages}` : ""}
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={page <= 1 || loading}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="rounded-lg border border-zinc-200 bg-white px-3 py-1.5 text-xs font-medium text-zinc-700 hover:bg-zinc-50 disabled:opacity-40"
            >
              Previous
            </button>
            <button
              type="button"
              disabled={totalPages === 0 || page >= totalPages || loading}
              onClick={() => setPage((p) => p + 1)}
              className="rounded-lg border border-zinc-200 bg-white px-3 py-1.5 text-xs font-medium text-zinc-700 hover:bg-zinc-50 disabled:opacity-40"
            >
              Next
            </button>
          </div>
        </div>
      </div>

      <CreateLeadModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        onCreated={(created) => {
          setBanner(`Created lead "${created.name}".`);
          setPage(1);
          triggerRefresh();
        }}
      />

      <ConfirmDialog
        open={deleteTarget !== null}
        title="Delete Lead"
        description={
          deleteTarget
            ? `Permanently delete "${deleteTarget.name}" along with its qualifications, notes, follow-ups, and activities?`
            : ""
        }
        confirmLabel="Delete Lead"
        loading={deleting}
        onCancel={() => setDeleteTarget(null)}
        onConfirm={handleConfirmDelete}
      />
    </div>
  );
}
