import { forward } from "@/lib/backend";

export async function GET(req: Request) {
  const q = new URL(req.url).searchParams.get("q") ?? "";
  return forward(`/places?q=${encodeURIComponent(q)}`);
}
