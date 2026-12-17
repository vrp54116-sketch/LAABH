import { NextRequest, NextResponse } from "next/server";

const BACKEND_URL = process.env.LAABH_BACKEND_URL ?? "http://127.0.0.1:8000";

export async function POST(request: NextRequest): Promise<NextResponse> {
  try {
    const body = await request.text();
    const upstream = await fetch(`${BACKEND_URL}/api/search/transition`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body,
      cache: "no-store",
    });
    const text = await upstream.text();
    return new NextResponse(text, {
      status: upstream.status,
      headers: {
        "Cache-Control": "no-store",
        "Content-Type": upstream.headers.get("Content-Type") ?? "application/json",
      },
    });
  } catch {
    return NextResponse.json(
      { detail: "Backend search service is unavailable." },
      { status: 502, headers: { "Cache-Control": "no-store" } },
    );
  }
}
