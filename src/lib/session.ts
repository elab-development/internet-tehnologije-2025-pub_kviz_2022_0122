import { cookies } from "next/headers";
import { AUTH_COOKIE, verifyAuthToken, type JwtUserClaims } from "@/lib/auth";

/** Ulogovani korisnik iz JWT kolačića ili null. */
export async function getSessionUser(): Promise<JwtUserClaims | null> {
  const token = (await cookies()).get(AUTH_COOKIE)?.value;
  if (!token) return null;
  try {
    return verifyAuthToken(token);
  } catch {
    return null;
  }
}

export function isOrganizer(user: JwtUserClaims | null): boolean {
  return user?.role === "ADMIN" || user?.role === "ORGANIZER";
}
