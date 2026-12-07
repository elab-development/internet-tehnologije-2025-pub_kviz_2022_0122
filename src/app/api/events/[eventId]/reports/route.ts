import { NextResponse } from "next/server";
import { db } from "@/db";
import { users } from "@/db/schema";
import { eq } from "drizzle-orm";
import { loadReportGroup } from "@/lib/reports";
import { getSessionUser, isOrganizer } from "@/lib/session";

/**
 * @swagger
 * /events/{eventId}/reports:
 *   get:
 *     tags: [Analysis]
 *     summary: AI izveštaji kola
 *     description: >
 *       Objavljeni opšti izveštaj vide svi ulogovani korisnici. Timski izveštaj vidi samo taj tim,
 *       a organizator i administrator vide sve timske izveštaje i nacrt koji čeka pregled.
 *     security:
 *       - cookieAuth: []
 *     parameters:
 *       - name: eventId
 *         in: path
 *         required: true
 *         schema:
 *           type: integer
 *     responses:
 *       200:
 *         description: Objavljeni izveštaji i (za organizatora) nacrt na čekanju
 *       401:
 *         description: Korisnik nije ulogovan
 */
export async function GET(_request: Request, { params }: { params: Promise<{ eventId: string }> }) {
  const user = await getSessionUser();
  if (!user) {
    return NextResponse.json({ error: "Niste ulogovani" }, { status: 401 });
  }
  const eventId = parseInt((await params).eventId, 10);
  if (Number.isNaN(eventId)) {
    return NextResponse.json({ error: "Nevalidan ID događaja" }, { status: 400 });
  }

  const organizer = isOrganizer(user);
  const published = await loadReportGroup(eventId, "PUBLISHED", false);
  const pending = organizer ? await loadReportGroup(eventId, "PENDING_REVIEW", true) : null;

  if (published && !organizer) {
    const [me] = await db.select({ teamId: users.teamId }).from(users).where(eq(users.id, Number(user.sub)));
    published.teams = published.teams.filter((report) => report.teamId === me?.teamId);
  }
  return NextResponse.json({ published, pending, canManage: organizer });
}
