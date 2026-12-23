import { NextResponse } from "next/server";

export async function POST(request: Request) {
  const { language } = await request.json();
  if (language !== "en" && language !== "id") {
    return NextResponse.json({ error: "Invalid language" }, { status: 400 });
  }
  const response = NextResponse.json({ language });
  response.cookies.set("sinyal_language", language, {
    httpOnly: true, sameSite: "lax", secure: process.env.NODE_ENV === "production",
    path: "/", maxAge: 365 * 86400,
  });
  return response;
}
