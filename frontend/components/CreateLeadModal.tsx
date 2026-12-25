"use client";

import React, { useEffect, useState } from "react";
import { Loader2, X } from "lucide-react";
import { ApiError, createLead } from "@/lib/api";
import type { Lead } from "@/lib/types";

interface CreateLeadModalProps {
  open: boolean;
  onClose: () => void;
  onCreated: (lead: Lead) => void;
}

const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function CreateLeadModal({ open, onClose, onCreated }: CreateLeadModalProps) {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [company, setCompany] = useState("");
  const [source, setSource] = useState("website");
  const [budget, setBudget] = useState("");
  const [timeline, setTimeline] = useState("");
  const [requirement, setRequirement] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape" && !submitting) onClose();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, submitting, onClose]);

  if (!open) return null;

  function validateForm(): string | null {
    const cleanName = name.trim();
    const cleanEmail = email.trim();
    const cleanPhone = phone.trim();
    const cleanReq = requirement.trim();
    const cleanBudget = budget.trim();

    if (!cleanName) return "Full name is required.";
    if (cleanName.length > 120) return "Full name must not exceed 120 characters.";
    if (cleanEmail && !EMAIL_REGEX.test(cleanEmail)) {
      return "Enter a valid email address or leave email blank.";
    }
    if (cleanPhone.length > 20) return "Phone number must not exceed 20 characters.";
    if (!cleanReq) return "Customer requirement is required.";
    if (cleanBudget) {
      const parsed = Number(cleanBudget);
      if (!Number.isFinite(parsed) || parsed < 0) {
        return "Budget must be a non-negative number.";
      }
    }
    return null;
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (submitting) return;
    const validationError = validateForm();
    if (validationError) {
      setError(validationError);
      return;
    }

    setError(null);
    setSubmitting(true);
    try {
      const created = await createLead({
        name: name.trim(),
        email: email.trim() || null,
        phone: phone.trim() || null,
        company: company.trim() || null,
        source: source.trim() || "website",
        timeline: timeline.trim() || null,
        requirement: requirement.trim(),
        budget: budget.trim() ? Number(budget.trim()) : null,
      });
      setName("");
      setEmail("");
      setPhone("");
      setCompany("");
      setSource("website");
      setBudget("");
      setTimeline("");
      setRequirement("");
      onCreated(created);
      onClose();
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Failed to create lead. Check your inputs."
      );
    } finally {
      setSubmitting(false);
    }
  }

  const inputClass =
    "w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-900 focus:outline-none";

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-zinc-950/40 p-4 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
      aria-labelledby="create-lead-title"
      onClick={() => {
        if (!submitting) onClose();
      }}
    >
      <div
        className="w-full max-w-lg rounded-xl border border-zinc-200 bg-white p-6 shadow-xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-4 border-b border-zinc-100 pb-4">
          <div>
            <h2 id="create-lead-title" className="text-base font-semibold text-zinc-950">
              Create New Lead
            </h2>
            <p className="mt-0.5 text-xs text-zinc-500">
              Saves the lead to PostgreSQL and queues automatic AI qualification.
            </p>
          </div>
          <button
            type="button"
            disabled={submitting}
            onClick={onClose}
            aria-label="Close modal"
            className="rounded-md p-1 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-700 disabled:opacity-50"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="mt-4 space-y-4">
          {error && (
            <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
              {error}
            </div>
          )}

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="lead-name" className="mb-1.5 block text-xs font-medium text-zinc-700">
                Full Name <span className="text-red-600">*</span>
              </label>
              <input
                id="lead-name"
                type="text"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g. Rohan Mehta"
                className={inputClass}
              />
            </div>

            <div>
              <label htmlFor="lead-email" className="mb-1.5 block text-xs font-medium text-zinc-700">
                Email
              </label>
              <input
                id="lead-email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="rohan@company.com"
                className={inputClass}
              />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="lead-company" className="mb-1.5 block text-xs font-medium text-zinc-700">
                Company
              </label>
              <input
                id="lead-company"
                type="text"
                value={company}
                onChange={(e) => setCompany(e.target.value)}
                placeholder="Acme Logistics"
                className={inputClass}
              />
            </div>

            <div>
              <label htmlFor="lead-phone" className="mb-1.5 block text-xs font-medium text-zinc-700">
                Phone
              </label>
              <input
                id="lead-phone"
                type="text"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                placeholder="+91 9876543210"
                className={inputClass}
              />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div>
              <label htmlFor="lead-source" className="mb-1.5 block text-xs font-medium text-zinc-700">
                Source <span className="text-red-600">*</span>
              </label>
              <select
                id="lead-source"
                value={source}
                onChange={(e) => setSource(e.target.value)}
                className={inputClass}
              >
                <option value="website">Website</option>
                <option value="hosted_form">Hosted Form</option>
                <option value="embedded_form">Embedded Form</option>
                <option value="website_webhook">Website Webhook</option>
                <option value="telegram">Telegram</option>
                <option value="email">Email</option>
                <option value="webhook">Webhook</option>
              </select>
            </div>

            <div>
              <label htmlFor="lead-budget" className="mb-1.5 block text-xs font-medium text-zinc-700">
                Budget
              </label>
              <input
                id="lead-budget"
                type="number"
                min="0"
                step="0.01"
                value={budget}
                onChange={(e) => setBudget(e.target.value)}
                placeholder="75000"
                className={inputClass}
              />
            </div>

            <div>
              <label htmlFor="lead-timeline" className="mb-1.5 block text-xs font-medium text-zinc-700">
                Timeline
              </label>
              <input
                id="lead-timeline"
                type="text"
                value={timeline}
                onChange={(e) => setTimeline(e.target.value)}
                placeholder="Within 1 month"
                className={inputClass}
              />
            </div>
          </div>

          <div>
            <label htmlFor="lead-requirement" className="mb-1.5 block text-xs font-medium text-zinc-700">
              Customer Requirement <span className="text-red-600">*</span>
            </label>
            <textarea
              id="lead-requirement"
              rows={4}
              required
              value={requirement}
              onChange={(e) => setRequirement(e.target.value)}
              placeholder="Describe scope, integrations, timeline, and commercial goals..."
              className={inputClass}
            />
          </div>

          <div className="flex justify-end gap-2.5 border-t border-zinc-100 pt-4">
            <button
              type="button"
              disabled={submitting}
              onClick={onClose}
              className="rounded-lg border border-zinc-200 bg-white px-4 py-2 text-xs font-medium text-zinc-700 hover:bg-zinc-50 disabled:opacity-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="inline-flex items-center gap-2 rounded-lg bg-zinc-900 px-4 py-2 text-xs font-semibold text-white hover:bg-zinc-800 disabled:opacity-60"
            >
              {submitting && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              {submitting ? "Creating Lead..." : "Create Lead"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
