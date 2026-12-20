import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import Link from "next/link";
import { Sparkles } from "lucide-react";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "LEADFLOW AI — CRM & AI Lead Qualification",
  description: "AI-powered lead management, deterministic scoring, and CRM automation",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-full bg-slate-950 text-slate-100 flex flex-col">
        <header className="sticky top-0 z-40 border-b border-slate-800/80 bg-slate-950/90 backdrop-blur">
          <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3.5 sm:px-6 lg:px-8">
            <Link href="/" className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-lg shadow-indigo-600/25">
                <Sparkles className="h-5 w-5" />
              </div>
              <div>
                <div className="text-base font-bold tracking-tight text-white">
                  LEADFLOW AI
                </div>
                <div className="text-xs text-slate-400">
                  Lead Qualification & CRM Platform
                </div>
              </div>
            </Link>

            <nav className="flex items-center gap-4 text-sm text-slate-300">
              <Link
                href="/"
                className="rounded-lg px-3 py-1.5 hover:bg-slate-800 hover:text-white"
              >
                Dashboard
              </Link>
              <a
                href={`${process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000"}/docs`}
                target="_blank"
                rel="noreferrer"
                className="rounded-lg border border-slate-800 px-3 py-1.5 text-xs text-slate-300 hover:border-slate-700 hover:text-white"
              >
                API Docs
              </a>
            </nav>
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6 lg:px-8">
          {children}
        </main>
      </body>
    </html>
  );
}
