import { NextResponse } from "next/server";

const BACKEND_URL = process.env.LAABH_BACKEND_URL ?? "http://127.0.0.1:8000";

export async function GET(): Promise<NextResponse> {
  try {
    const upstream = await fetch(`${BACKEND_URL}/api/search/meta`, {
      cache: "no-store",
    });
    const text = await upstream.text();
    return new NextResponse(text, {
      status: upstream.status,
      headers: {
        "Content-Type": upstream.headers.get("Content-Type") ?? "application/json",
      },
    });
  } catch {
    return NextResponse.json(
      { detail: "Backend search service is unavailable." },
      { status: 502 },
    );
  }
}
