import { NextResponse, type NextRequest } from "next/server";

// Protección del dashboard con usuario y contraseña (HTTP Basic). Para varios usuarios, cambia a Clerk o Auth.js.
export function proxy(request: NextRequest) {
  const user = process.env.DASHBOARD_USER;
  const pass = process.env.DASHBOARD_PASSWORD;
  if (!user || !pass) {
    return process.env.NODE_ENV === "production"
      ? new NextResponse("Configura DASHBOARD_USER y DASHBOARD_PASSWORD", { status: 503 })
      : NextResponse.next();
  }
  const header = request.headers.get("authorization") ?? "";
  const [scheme, encoded] = header.split(" ");
  if (scheme === "Basic" && encoded) {
    const [u, ...rest] = atob(encoded).split(":");
    if (u === user && rest.join(":") === pass) return NextResponse.next();
  }
  return new NextResponse("Autenticación requerida", {
    status: 401,
    headers: { "WWW-Authenticate": 'Basic realm="JobHunter AI"' },
  });
}

export const config = { matcher: ["/((?!_next/static|_next/image|favicon.ico|api/health).*)"] };
