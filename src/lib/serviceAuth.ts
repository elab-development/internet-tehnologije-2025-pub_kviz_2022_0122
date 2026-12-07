import { timingSafeEqual } from "crypto";

export const SERVICE_KEY_HEADER = "x-service-key";

/** Provera servisnog ključa za interne rute koje poziva agentski servis. */
export function hasValidServiceKey(request: Request): boolean {
  const expected = process.env.AGENT_SERVICE_KEY;
  const received = request.headers.get(SERVICE_KEY_HEADER);
  if (!expected || !received) return false;
  const a = Buffer.from(expected);
  const b = Buffer.from(received);
  return a.length === b.length && timingSafeEqual(a, b);
}
