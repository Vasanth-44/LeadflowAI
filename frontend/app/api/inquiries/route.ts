import { NextRequest, NextResponse } from "next/server";
import { handleInquirySubmission } from "@/lib/inquiry-handler";

export const maxDuration = 60;

export async function POST(request: NextRequest) {
  const result = await handleInquirySubmission(request);
  return NextResponse.json(result.body, { status: result.status });
}
