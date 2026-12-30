import { forward } from "@/lib/backend";

export async function POST(req: Request) {
  return forward("/report", { method: "POST", headers: { "content-type": "application/json" }, body: await req.text() });
}
