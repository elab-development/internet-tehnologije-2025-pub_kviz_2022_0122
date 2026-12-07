import { NextResponse } from "next/server";
import { db } from "@/db";
import { events, reports, users } from "@/db/schema";
import { and, desc, eq } from "drizzle-orm";
import { getSessionUser, isOrganizer } from "@/lib/session";

/**
 * @swagger
 * /team/{teamId}/reports:
 *   get:
 *     tags: [Analysis]
 *     summary: Objavljeni AI izveštaji tima
 *     description: Poslednjih 10 objavljenih izveštaja za tim. Dostupno članovima tog tima, organizatoru i administratoru.
 *     security:
 *       - cookieAuth: []
 *     parameters:
 *       - name: teamId
 *         in: path
 *         required: true
 *         schema:
 *           type: integer
 *     responses:
 *       200:
 *         description: Lista izveštaja
 *       401:
 *         description: Korisnik nije ulogovan
 *       403:
 *         description: Izveštaji su dostupni samo članovima tima
 */
export async function GET(_request: Request, { params }: { params: Promise<{ teamId: string }> }) {
  const user = await getSessionUser();
  if (!user) {
    return NextResponse.json({ error: "Niste ulogovani" }, { status: 401 });
  }
  const teamId = parseInt((await params).teamId, 10);
  if (Number.isNaN(teamId)) {
    return NextResponse.json({ error: "Nevalidan ID tima" }, { status: 400 });
  }
  if (!isOrganizer(user)) {
    const [me] = await db.select({ teamId: users.teamId }).from(users).where(eq(users.id, Number(user.sub)));
    if (me?.teamId !== teamId) {
      return NextResponse.json({ error: "Izveštaji su dostupni samo članovima tima" }, { status: 403 });
    }
  }
  const rows = await db
    .select({
      id: reports.id,
      eventId: reports.eventId,
      eventName: events.name,
      eventDate: events.eventDate,
      content: reports.content,
      publishedAt: reports.publishedAt,
    })
    .from(reports)
    .innerJoin(events, eq(reports.eventId, events.id))
    .where(and(eq(reports.teamId, teamId), eq(reports.status, "PUBLISHED")))
    .orderBy(desc(events.eventDate))
    .limit(10);
  return NextResponse.json(rows);
}
