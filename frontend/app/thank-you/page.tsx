import React from "react";
import Link from "next/link";
import { ArrowLeft, CheckCircle2, Layers, MailCheck } from "lucide-react";

const DEFAULT_FORM_PATH = "/submit-inquiry?agency=leadflow&utm_source=chatgpt.com";

export default async function ThankYouPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const params = await searchParams;
  const agency = typeof params.agency === "string" ? params.agency : null;
  const utm = typeof params.utm_source === "string" ? params.utm_source : null;
  const qs = new URLSearchParams();
  if (agency) qs.set("agency", agency);
  if (utm) qs.set("utm_source", utm);
  const backHref = qs.toString() ? `/submit-inquiry?${qs.toString()}` : DEFAULT_FORM_PATH;

  return (
    <div className="min-h-screen bg-[#f8fafc] text-slate-900">
      <header className="border-b border-slate-200/80 bg-white">
        <div className="mx-auto flex max-w-4xl items-center justify-between px-4 py-4 sm:px-6">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#0b1120] text-white">
              <Layers className="h-4 w-4" />
            </div>
            <span className="text-sm font-bold tracking-tight text-slate-950">
              Leadflow AI
            </span>
          </div>
        </div>
      </header>

      <main className="mx-auto flex max-w-2xl flex-col items-center px-4 py-16 text-center sm:px-6 sm:py-24">
        <div className="w-full rounded-2xl border border-slate-200 bg-white p-8 shadow-xs sm:p-10">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-emerald-50 text-emerald-600">
            <CheckCircle2 className="h-6 w-6" />
          </div>

          <h1 className="mt-5 text-2xl font-bold tracking-tight text-slate-950 sm:text-3xl">
            Thank you for reaching out.
          </h1>
          <p className="mt-3 text-sm leading-relaxed text-slate-600 sm:text-base">
            We&apos;ve received your inquiry successfully. Our team will review your request and get back to you shortly.
          </p>

          <div className="mt-6 flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-xs text-slate-600">
            <MailCheck className="h-4 w-4 shrink-0 text-slate-500" />
            A confirmation email has been queued for the email address you submitted.
          </div>

          <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
            <Link
              href={backHref}
              className="inline-flex items-center gap-2 rounded-lg bg-[#0b1120] px-4 py-2.5 text-xs font-semibold text-white hover:bg-slate-800"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Submit Another Inquiry
            </Link>
          </div>
        </div>
      </main>
    </div>
  );
}
