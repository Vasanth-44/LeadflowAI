import React from "react";
import Link from "next/link";
import { Layers } from "lucide-react";
import { PublicInquiryForm } from "@/components/PublicInquiryForm";

export default function SubmitInquiryPage() {
  return (
    <div className="min-h-screen bg-[#f8fafc] text-slate-900">
      {/* Subtle Top Brand Bar inspired by crisp SaaS intake layout */}
      <header className="border-b border-slate-200/80 bg-white/90 backdrop-blur-xs">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-4 sm:px-6 lg:px-8">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#0b1120] text-white">
              <Layers className="h-4 w-4" />
            </div>
            <div>
              <div className="text-sm font-bold tracking-tight text-slate-950">
                Leadflow AI
              </div>
              <div className="text-[11px] text-slate-500">
                Client Project Intake
              </div>
            </div>
          </div>

          <Link
            href="/"
            className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-600 transition-colors hover:border-slate-300 hover:text-slate-900"
          >
            Team Dashboard
          </Link>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-10 sm:px-6 lg:px-8 lg:py-14">
        <div className="grid grid-cols-1 gap-10 lg:grid-cols-12 lg:items-start">
          {/* Left Column: Editorial Headline + Navy Context Preview Card */}
          <div className="space-y-6 lg:col-span-5">
            <div className="inline-flex items-center gap-2 rounded-full border border-slate-200 bg-white px-3 py-1 text-xs font-medium text-slate-700 shadow-2xs">
              <span className="h-2 w-2 rounded-full bg-emerald-500" />
              Direct project inquiry portal
            </div>

            <div>
              <h1 className="text-3xl font-bold tracking-tight text-slate-950 sm:text-4xl">
                Tell us about your project
              </h1>
              <p className="mt-3 text-base leading-relaxed text-slate-600">
                Share a few details about what you&apos;re looking for. Our team will review your request and get back to you.
              </p>
            </div>

            {/* Dark Ink Preview Card inspired by screenshot */}
            <div className="rounded-2xl bg-[#0b1120] p-6 text-slate-100 shadow-xl">
              <div className="flex items-center justify-between border-b border-slate-800 pb-4">
                <div>
                  <div className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
                    What happens next
                  </div>
                  <div className="mt-0.5 text-sm font-semibold text-white">
                    Structured review workflow
                  </div>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-2.5 py-0.5 text-[11px] font-medium text-slate-300">
                  3 Steps
                </span>
              </div>

              <div className="mt-4 space-y-3">
                <div className="rounded-xl border border-slate-800 bg-[#111827] p-3.5">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold text-white">
                      1. Instant confirmation
                    </span>
                    <span className="rounded bg-emerald-500/15 px-2 py-0.5 text-[10px] font-semibold text-emerald-300">
                      Email
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-slate-400">
                    You receive an email confirmation as soon as your inquiry is recorded.
                  </p>
                </div>

                <div className="rounded-xl border border-slate-800 bg-[#111827] p-3.5">
                  <div className="text-xs font-semibold text-white">
                    2. Scope & requirement review
                  </div>
                  <p className="mt-1 text-xs text-slate-400">
                    Our team reviews your goals, timeline, and technical requirements.
                  </p>
                </div>

                <div className="rounded-xl border border-slate-800 bg-[#111827] p-3.5">
                  <div className="text-xs font-semibold text-white">
                    3. Personalized follow-up
                  </div>
                  <p className="mt-1 text-xs text-slate-400">
                    A specialist reaches out directly to discuss next steps.
                  </p>
                </div>
              </div>
            </div>
          </div>

          {/* Right Column: Clean Form Card */}
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs sm:p-8 lg:col-span-7">
            <PublicInquiryForm source="hosted_form" />
          </div>
        </div>
      </main>
    </div>
  );
}
