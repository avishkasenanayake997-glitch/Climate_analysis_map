const BACKEND_URL = process.env.BACKEND_URL || "http://127.0.0.1:4200";

/** Forward a request to the climate API and turn every failure into { error }. */
export async function forward(path: string, init?: RequestInit): Promise<Response> {
  let res: Response;
  try {
    res = await fetch(`${BACKEND_URL}${path}`, { ...init, cache: "no-store" });
  } catch {
    return Response.json({ error: "The climate service is not running. Start the project with: npm run dev" }, { status: 503 });
  }
  const body = await res.json().catch(() => null);
  if (res.ok) return Response.json(body);
  const error = typeof body?.detail === "string" ? body.detail : "The request was not valid.";
  return Response.json({ error }, { status: res.status });
}
