import React from "react";
import { PublicInquiryForm } from "@/components/PublicInquiryForm";

export default function EmbedInquiryPage() {
  return (
    <div className="min-h-screen bg-white p-4 text-slate-900 sm:p-6">
      <div className="mx-auto max-w-2xl rounded-xl border border-slate-200 bg-white p-5 sm:p-6">
        <div className="mb-5 border-b border-slate-100 pb-4">
          <h1 className="text-lg font-bold tracking-tight text-slate-950">
            Tell us about your project
          </h1>
          <p className="mt-1 text-xs text-slate-600">
            Share a few details about what you&apos;re looking for. Our team will review your request and get back to you.
          </p>
        </div>
        <PublicInquiryForm source="embedded_form" embedded />
      </div>
    </div>
  );
}
