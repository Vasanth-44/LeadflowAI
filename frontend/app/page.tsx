"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  Activity,
  ArrowRight,
  Flame,
  Plus,
  RefreshCw,
  Search,
  Snowflake,
  Sparkles,
  Sun,
  Users,
} from "lucide-react";
import { StatusBadge } from "@/components/Badges";
import { CreateLeadModal } from "@/components/CreateLeadModal";
import { ApiError, getLeadAnalytics, listLeads } from "@/lib/api";
import type { Lead, LeadAnalytics } from "@/lib/types";

const STATUS_OPTIONS = ["", "NEW", "CONTACTED", "QUALIFIED", "CONVERTED", "DISQUALIFIED"];
const SOURCE_OPTIONS = ["", "website", "telegram", "email", "webhook"];

function formatCurrency(value: string | number | null): string {
  if (value === null || value === undefined || value === "") return "—";
  const num = Number(value);
  if (!Number.isFinite(num)) return String(value);
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(num);
}

function formatDate(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString("en-IN", {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

export default function DashboardPage() {
  const [analytics, setAnalytics] = useState<LeadAnalytics | null>(null);
  const [leads, setLeads] = useState<Lead[]>([]);
  const [total, setTotal] = useState(0);
  const [totalPages, setTotalPages] = useState(0);
  const [page, setPage] = useState(1);
  const pageSize = 10;

  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [sourceFilter, setSourceFilter] = useState("");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [analyticsData, leadsData] = await Promise.all([
        getLeadAnalytics(),
        listLeads({
          page,
          page_size: pageSize,
          status: statusFilter || undefined,
          source: sourceFilter || undefined,
          search: search || undefined,
        }),
      ]);
      setAnalytics(analyticsData);
      setLeads(leadsData.items);
      setTotal(leadsData.total);
      setTotalPages(leadsData.total_pages);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Could not reach FastAPI backend. Ensure Uvicorn is running on port 8000."
      );
    } finally {
      setLoading(false);
    }
  }, [page, statusFilter, sourceFilter, search]);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [analyticsData, leadsData] = await Promise.all([
          getLeadAnalytics(),
          listLeads({
            page,
            page_size: pageSize,
            status: statusFilter || undefined,
            source: sourceFilter || undefined,
            search: search || undefined,
          }),
        ]);
        if (cancelled) return;
        setError(null);
        setAnalytics(analyticsData);
        setLeads(leadsData.items);
        setTotal(leadsData.total);
        setTotalPages(leadsData.total_pages);
      } catch (err) {
        if (cancelled) return;
        setError(
          err instanceof ApiError
            ? err.message
            : "Could not reach FastAPI backend. Ensure Uvicorn is running on port 8000."
        );
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [page, statusFilter, sourceFilter, search]);

  function handleSearchSubmit(e: React.FormEvent) {
    e.preventDefault();
    setPage(1);
    setSearch(searchInput.trim());
  }

  return (
    <div className="space-y-6">
      {/* Header Row */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">
            Lead Pipeline & AI Analytics
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Monitor incoming enquiries, inspect Gemini qualification scores, and manage sales status.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={loadDashboard}
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2 text-sm font-medium text-slate-200 hover:bg-slate-800 disabled:opacity-50"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
          <button
            type="button"
            onClick={() => setModalOpen(true)}
            className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2 text-sm font-semibold text-white shadow-lg shadow-indigo-600/20 hover:bg-indigo-500"
          >
            <Plus className="h-4 w-4" />
            New Lead
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
          {error}
        </div>
      )}

      {/* Analytics Cards */}
      <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-6">
        <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-4">
          <div className="flex items-center justify-between text-xs font-medium text-slate-400">
            <span>Total Leads</span>
            <Users className="h-4 w-4 text-indigo-400" />
          </div>
          <div className="mt-2 text-2xl font-bold text-white">
            {analytics?.total_leads ?? "—"}
          </div>
        </div>

        <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-4">
          <div className="flex items-center justify-between text-xs font-medium text-slate-400">
            <span>AI Qualified</span>
            <Sparkles className="h-4 w-4 text-emerald-400" />
          </div>
          <div className="mt-2 text-2xl font-bold text-white">
            {analytics?.qualified_leads ?? "—"}
          </div>
        </div>

        <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-4">
          <div className="flex items-center justify-between text-xs font-medium text-slate-400">
            <span>Avg AI Score</span>
            <Activity className="h-4 w-4 text-cyan-400" />
          </div>
          <div className="mt-2 text-2xl font-bold text-white">
            {analytics?.average_score !== null && analytics?.average_score !== undefined
              ? `${analytics.average_score}/100`
              : "—"}
          </div>
        </div>

        <div className="rounded-2xl border border-rose-500/30 bg-rose-950/20 p-4">
          <div className="flex items-center justify-between text-xs font-medium text-rose-300">
            <span>HOT Leads</span>
            <Flame className="h-4 w-4 text-rose-400" />
          </div>
          <div className="mt-2 text-2xl font-bold text-rose-200">
            {analytics?.by_priority?.HOT ?? 0}
          </div>
        </div>

        <div className="rounded-2xl border border-amber-500/30 bg-amber-950/20 p-4">
          <div className="flex items-center justify-between text-xs font-medium text-amber-300">
            <span>WARM Leads</span>
            <Sun className="h-4 w-4 text-amber-400" />
          </div>
          <div className="mt-2 text-2xl font-bold text-amber-200">
            {analytics?.by_priority?.WARM ?? 0}
          </div>
        </div>

        <div className="rounded-2xl border border-sky-500/30 bg-sky-950/20 p-4">
          <div className="flex items-center justify-between text-xs font-medium text-sky-300">
            <span>COLD Leads</span>
            <Snowflake className="h-4 w-4 text-sky-400" />
          </div>
          <div className="mt-2 text-2xl font-bold text-sky-200">
            {analytics?.by_priority?.COLD ?? 0}
          </div>
        </div>
      </section>

      {/* Source & Status Breakdown Strip */}
      {analytics && (
        <section className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-4">
            <h2 className="mb-2.5 text-xs font-semibold uppercase tracking-wider text-slate-400">
              Sales Lifecycle Breakdown
            </h2>
            <div className="flex flex-wrap gap-2">
              {Object.entries(analytics.by_status).length === 0 ? (
                <span className="text-xs text-slate-500">No leads yet</span>
              ) : (
                Object.entries(analytics.by_status).map(([st, count]) => (
                  <div
                    key={st}
                    className="flex items-center gap-2 rounded-lg border border-slate-800 bg-slate-950/80 px-3 py-1.5 text-xs"
                  >
                    <StatusBadge status={st} />
                    <span className="font-semibold text-white">{count}</span>
                  </div>
                ))
              )}
            </div>
          </div>

          <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-4">
            <h2 className="mb-2.5 text-xs font-semibold uppercase tracking-wider text-slate-400">
              Lead Sources
            </h2>
            <div className="flex flex-wrap gap-2">
              {Object.entries(analytics.by_source).length === 0 ? (
                <span className="text-xs text-slate-500">No sources yet</span>
              ) : (
                Object.entries(analytics.by_source).map(([src, count]) => (
                  <div
                    key={src}
                    className="flex items-center gap-2 rounded-lg border border-slate-800 bg-slate-950/80 px-3 py-1.5 text-xs text-slate-200"
                  >
                    <span className="capitalize text-slate-400">{src}</span>
                    <span className="font-semibold text-white">{count}</span>
                  </div>
                ))
              )}
            </div>
          </div>
        </section>
      )}

      {/* Search & Filters */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
        <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
          <form onSubmit={handleSearchSubmit} className="flex flex-1 gap-2">
            <div className="relative flex-1">
              <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
              <input
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                placeholder="Search leads by name or email..."
                className="w-full rounded-xl border border-slate-700 bg-slate-950 py-2 pl-9 pr-3 text-sm text-white placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
              />
            </div>
            <button
              type="submit"
              className="rounded-xl border border-slate-700 bg-slate-800 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700"
            >
              Search
            </button>
          </form>

          <div className="flex flex-wrap items-center gap-3">
            <select
              aria-label="Filter by status"
              value={statusFilter}
              onChange={(e) => {
                setPage(1);
                setStatusFilter(e.target.value);
              }}
              className="rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-200 focus:border-indigo-500 focus:outline-none"
            >
              <option value="">All Statuses</option>
              {STATUS_OPTIONS.filter(Boolean).map((st) => (
                <option key={st} value={st}>
                  {st}
                </option>
              ))}
            </select>

            <select
              aria-label="Filter by source"
              value={sourceFilter}
              onChange={(e) => {
                setPage(1);
                setSourceFilter(e.target.value);
              }}
              className="rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-200 focus:border-indigo-500 focus:outline-none"
            >
              <option value="">All Sources</option>
              {SOURCE_OPTIONS.filter(Boolean).map((src) => (
                <option key={src} value={src}>
                  {src}
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* Leads Table */}
        <div className="mt-4 overflow-x-auto">
          <table className="w-full border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-slate-800 text-xs uppercase tracking-wider text-slate-400">
                <th className="px-3 py-3 font-medium">Lead</th>
                <th className="px-3 py-3 font-medium">Source</th>
                <th className="px-3 py-3 font-medium">Budget</th>
                <th className="px-3 py-3 font-medium">Status</th>
                <th className="px-3 py-3 font-medium">Created</th>
                <th className="px-3 py-3 text-right font-medium">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {loading ? (
                <tr>
                  <td colSpan={6} className="px-3 py-8 text-center text-slate-400">
                    Loading leads...
                  </td>
                </tr>
              ) : leads.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-3 py-8 text-center text-slate-400">
                    No matching leads found.
                  </td>
                </tr>
              ) : (
                leads.map((lead) => (
                  <tr
                    key={lead.id}
                    className="transition-colors hover:bg-slate-800/40"
                  >
                    <td className="px-3 py-3.5">
                      <Link
                        href={`/leads/${lead.id}`}
                        className="font-semibold text-white hover:text-indigo-400"
                      >
                        {lead.name}
                      </Link>
                      <div className="text-xs text-slate-400">
                        {lead.email || "No email"}
                        {lead.phone ? ` · ${lead.phone}` : ""}
                      </div>
                    </td>
                    <td className="px-3 py-3.5">
                      <span className="rounded-md border border-slate-700 bg-slate-950 px-2 py-0.5 text-xs capitalize text-slate-300">
                        {lead.source}
                      </span>
                    </td>
                    <td className="px-3 py-3.5 font-mono text-xs text-slate-200">
                      {formatCurrency(lead.budget)}
                    </td>
                    <td className="px-3 py-3.5">
                      <StatusBadge status={lead.status} />
                    </td>
                    <td className="px-3 py-3.5 text-xs text-slate-400">
                      {formatDate(lead.created_at)}
                    </td>
                    <td className="px-3 py-3.5 text-right">
                      <Link
                        href={`/leads/${lead.id}`}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-200 hover:border-indigo-500 hover:text-white"
                      >
                        Inspect
                        <ArrowRight className="h-3.5 w-3.5" />
                      </Link>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination */}
        <div className="mt-4 flex flex-col items-center justify-between gap-2 border-t border-slate-800 pt-4 text-xs text-slate-400 sm:flex-row">
          <div>
            Showing {leads.length} of {total} lead{total === 1 ? "" : "s"}
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="rounded-lg border border-slate-700 px-3 py-1.5 text-slate-200 hover:bg-slate-800 disabled:opacity-40"
            >
              Previous
            </button>
            <span>
              Page {totalPages === 0 ? 0 : page} of {totalPages}
            </span>
            <button
              type="button"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => p + 1)}
              className="rounded-lg border border-slate-700 px-3 py-1.5 text-slate-200 hover:bg-slate-800 disabled:opacity-40"
            >
              Next
            </button>
          </div>
        </div>
      </section>

      <CreateLeadModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        onCreated={() => {
          setPage(1);
          loadDashboard();
        }}
      />
    </div>
  );
}
