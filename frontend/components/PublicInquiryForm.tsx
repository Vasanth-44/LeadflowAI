"use client";

import React, { useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, CheckCircle2, Loader2, Lock } from "lucide-react";

const INDUSTRIES = [
  "Technology / SaaS",
  "E-Commerce & Retail",
  "Healthcare",
  "Finance & Fintech",
  "Real Estate",
  "Education",
  "Marketing & Media",
  "Other",
];

const PROJECT_TYPES = [
  "Web Application",
  "E-Commerce Platform",
  "CRM & Workflow Automation",
  "AI Integration",
  "Mobile App",
  "Consulting / Technical Audit",
  "Other",
];

const TIMELINES = [
  "Immediate (1–2 weeks)",
  "Within 1 month",
  "1–3 months",
  "Flexible / Exploratory",
];

const CURRENCIES = ["INR", "USD", "EUR", "GBP"];
const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function PublicInquiryForm({
  source = "hosted_form",
  embedded = false,
}: {
  source?: "hosted_form" | "embedded_form";
  embedded?: boolean;
}) {
  const router = useRouter();
  const idempotencyRef = useRef<string | null>(null);

  function getOrCreateIdempotencyKey(): string {
    if (!idempotencyRef.current) {
      idempotencyRef.current =
        typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
          ? crypto.randomUUID()
          : `inq-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
    }
    return idempotencyRef.current;
  }

  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [company, setCompany] = useState("");
  const [industry, setIndustry] = useState("");
  const [projectType, setProjectType] = useState("");
  const [budget, setBudget] = useState("");
  const [budgetCurrency, setBudgetCurrency] = useState("INR");
  const [timeline, setTimeline] = useState("");
  const [requirement, setRequirement] = useState("");
  const [additionalNotes, setAdditionalNotes] = useState("");
  const [honeypot, setHoneypot] = useState("");

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [embeddedSuccess, setEmbeddedSuccess] = useState(false);

  function validate(): string | null {
    if (!name.trim()) return "Please enter your full name.";
    if (!email.trim() || !EMAIL_REGEX.test(email.trim())) {
      return "Please enter a valid work or personal email address.";
    }
    if (!requirement.trim()) {
      return "Please share a brief description of your project or service requirement.";
    }
    if (budget.trim()) {
      const n = Number(budget.trim());
      if (!Number.isFinite(n) || n < 0) {
        return "Estimated budget must be a valid non-negative number.";
      }
    }
    return null;
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (submitting) return;

    const validationErr = validate();
    if (validationErr) {
      setError(validationErr);
      return;
    }

    setError(null);
    setSubmitting(true);
    try {
      const res = await fetch("/api/inquiries", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: name.trim(),
          email: email.trim(),
          phone: phone.trim() || null,
          company: company.trim() || null,
          industry: industry || null,
          project_type: projectType || null,
          source,
          requirement: requirement.trim(),
          budget: budget.trim() ? Number(budget.trim()) : null,
          budget_currency: budgetCurrency,
          timeline: timeline || null,
          additional_notes: additionalNotes.trim() || null,
          idempotency_key: getOrCreateIdempotencyKey(),
          agency_slug:
            (typeof window !== "undefined"
              ? new URLSearchParams(window.location.search).get("agency")
              : null) || "default",
          website_url_confirm: honeypot,
        }),
      });

      const data = (await res.json().catch(() => ({}))) as {
        ok?: boolean;
        error?: string;
      };

      if (!res.ok || !data.ok) {
        setError(data.error || "Unable to submit your inquiry. Please try again.");
        return;
      }

      // Reset idempotency token only after successful submission
      idempotencyRef.current = null;

      if (embedded) {
        setEmbeddedSuccess(true);
      } else {
        const search =
          typeof window !== "undefined" ? window.location.search : "";
        router.push(`/thank-you${search}`);
      }
    } catch {
      setError("Network error while sending your inquiry. Please retry.");
    } finally {
      setSubmitting(false);
    }
  }

  if (embeddedSuccess) {
    return (
      <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center shadow-xs">
        <div className="mx-auto flex h-11 w-11 items-center justify-center rounded-full bg-emerald-50 text-emerald-600">
          <CheckCircle2 className="h-6 w-6" />
        </div>
        <h2 className="mt-4 text-lg font-semibold text-slate-900">
          Thank you for reaching out.
        </h2>
        <p className="mt-2 text-sm text-slate-600">
          We&apos;ve received your inquiry successfully. Our team will review your request and get back to you shortly.
        </p>
      </div>
    );
  }

  const inputClass =
    "w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 placeholder-slate-400 transition-colors focus:border-slate-900 focus:outline-none";

  return (
    <form onSubmit={handleSubmit} noValidate className="space-y-5">
      {error && (
        <div
          role="alert"
          className="rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs font-medium text-rose-700"
        >
          {error}
        </div>
      )}

      {/* Hidden spam honeypot */}
      <div className="sr-only" aria-hidden="true">
        <label htmlFor="website_url_confirm">Leave this field blank</label>
        <input
          id="website_url_confirm"
          name="website_url_confirm"
          tabIndex={-1}
          autoComplete="off"
          value={honeypot}
          onChange={(e) => setHoneypot(e.target.value)}
        />
      </div>

      {/* Contact Basics */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <div>
          <label htmlFor="inq-name" className="mb-1.5 block text-xs font-semibold text-slate-700">
            Full Name <span className="text-rose-600">*</span>
          </label>
          <input
            id="inq-name"
            required
            maxLength={120}
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Alex Morgan"
            className={inputClass}
          />
        </div>

        <div>
          <label htmlFor="inq-email" className="mb-1.5 block text-xs font-semibold text-slate-700">
            Email Address <span className="text-rose-600">*</span>
          </label>
          <input
            id="inq-email"
            type="email"
            required
            maxLength={255}
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="alex@company.com"
            className={inputClass}
          />
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <div>
          <label htmlFor="inq-phone" className="mb-1.5 block text-xs font-semibold text-slate-700">
            Phone Number <span className="font-normal text-slate-400">(Optional)</span>
          </label>
          <input
            id="inq-phone"
            maxLength={20}
            value={phone}
            onChange={(e) => setPhone(e.target.value)}
            placeholder="+91 98765 43210"
            className={inputClass}
          />
        </div>

        <div>
          <label htmlFor="inq-company" className="mb-1.5 block text-xs font-semibold text-slate-700">
            Company Name <span className="font-normal text-slate-400">(Optional)</span>
          </label>
          <input
            id="inq-company"
            maxLength={120}
            value={company}
            onChange={(e) => setCompany(e.target.value)}
            placeholder="Northstar Studio"
            className={inputClass}
          />
        </div>
      </div>

      {/* Project Context */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <div>
          <label htmlFor="inq-industry" className="mb-1.5 block text-xs font-semibold text-slate-700">
            Industry <span className="font-normal text-slate-400">(Optional)</span>
          </label>
          <select
            id="inq-industry"
            value={industry}
            onChange={(e) => setIndustry(e.target.value)}
            className={inputClass}
          >
            <option value="">Select industry...</option>
            {INDUSTRIES.map((ind) => (
              <option key={ind} value={ind}>
                {ind}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label htmlFor="inq-project-type" className="mb-1.5 block text-xs font-semibold text-slate-700">
            Project Type <span className="font-normal text-slate-400">(Optional)</span>
          </label>
          <select
            id="inq-project-type"
            value={projectType}
            onChange={(e) => setProjectType(e.target.value)}
            className={inputClass}
          >
            <option value="">Select project type...</option>
            {PROJECT_TYPES.map((pt) => (
              <option key={pt} value={pt}>
                {pt}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Budget & Timeline */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <div>
          <label htmlFor="inq-budget" className="mb-1.5 block text-xs font-semibold text-slate-700">
            Estimated Budget <span className="font-normal text-slate-400">(Optional)</span>
          </label>
          <input
            id="inq-budget"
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
          <label htmlFor="inq-currency" className="mb-1.5 block text-xs font-semibold text-slate-700">
            Currency
          </label>
          <select
            id="inq-currency"
            value={budgetCurrency}
            onChange={(e) => setBudgetCurrency(e.target.value)}
            className={inputClass}
          >
            {CURRENCIES.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label htmlFor="inq-timeline" className="mb-1.5 block text-xs font-semibold text-slate-700">
            Expected Timeline <span className="font-normal text-slate-400">(Optional)</span>
          </label>
          <select
            id="inq-timeline"
            value={timeline}
            onChange={(e) => setTimeline(e.target.value)}
            className={inputClass}
          >
            <option value="">Select timeline...</option>
            {TIMELINES.map((tl) => (
              <option key={tl} value={tl}>
                {tl}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Requirement */}
      <div>
        <label htmlFor="inq-requirement" className="mb-1.5 block text-xs font-semibold text-slate-700">
          Project / Service Requirement <span className="text-rose-600">*</span>
        </label>
        <textarea
          id="inq-requirement"
          required
          rows={4}
          maxLength={5000}
          value={requirement}
          onChange={(e) => setRequirement(e.target.value)}
          placeholder="Tell us what you want to build, key goals, or challenges you'd like help solving..."
          className={inputClass}
        />
      </div>

      <div>
        <label htmlFor="inq-notes" className="mb-1.5 block text-xs font-semibold text-slate-700">
          Additional Project Information <span className="font-normal text-slate-400">(Optional)</span>
        </label>
        <textarea
          id="inq-notes"
          rows={2}
          maxLength={3000}
          value={additionalNotes}
          onChange={(e) => setAdditionalNotes(e.target.value)}
          placeholder="Links, existing stack, or anything else helpful to know..."
          className={inputClass}
        />
      </div>

      <div className="flex flex-col gap-3 border-t border-slate-100 pt-4 sm:flex-row sm:items-center sm:justify-between">
        <p className="flex items-center gap-1.5 text-xs text-slate-500">
          <Lock className="h-3.5 w-3.5 shrink-0 text-slate-400" />
          Used strictly to review your request and send your confirmation email.
        </p>

        <button
          type="submit"
          disabled={submitting}
          className="inline-flex items-center justify-center gap-2 rounded-lg bg-[#0b1120] px-5 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-slate-800 disabled:opacity-60"
        >
          {submitting ? (
            <>
              <Loader2 className="h-4 w-4 animate-spin" />
              Submitting...
            </>
          ) : (
            <>
              Submit Inquiry
              <ArrowRight className="h-4 w-4" />
            </>
          )}
        </button>
      </div>
    </form>
  );
}
