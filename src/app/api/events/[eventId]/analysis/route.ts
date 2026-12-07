import { NextResponse } from "next/server";
import { db } from "@/db";
import { events } from "@/db/schema";
import { eq } from "drizzle-orm";
import { AgentError, startAnalysis } from "@/lib/agent";
import { loadReportGroup, saveDrafts } from "@/lib/reports";
import { getSessionUser, isOrganizer } from "@/lib/session";

export const maxDuration = 300;

/**
 * @swagger
 * /events/{eventId}/analysis:
 *   post:
 *     tags: [Analysis]
 *     summary: Pokreni AI analizu kola
 *     description: >
 *       Poziva agent-servis, koji povlači podatke, računa metrike i piše nacrte izveštaja.
 *       Nacrti se čuvaju sa statusom PENDING_REVIEW i čekaju odluku organizatora. Samo organizator/administrator.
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
 *         description: Nacrt izveštaja koji čeka pregled
 *       401:
 *         description: Korisnik nije ulogovan
 *       403:
 *         description: Samo organizatori i administratori mogu pokrenuti analizu
 *       404:
 *         description: Događaj nije pronađen
 *       422:
 *         description: Kolo još nije odigrano ili nema poene po rundama
 *       502:
 *         description: AI servis nije dostupan
 */
export async function POST(_request: Request, { params }: { params: Promise<{ eventId: string }> }) {
  const user = await getSessionUser();
  if (!user) {
    return NextResponse.json({ error: "Niste ulogovani" }, { status: 401 });
  }
  if (!isOrganizer(user)) {
    return NextResponse.json({ error: "Samo organizatori i administratori mogu pokrenuti analizu" }, { status: 403 });
  }
  const eventId = parseInt((await params).eventId, 10);
  const [event] = Number.isNaN(eventId) ? [] : await db.select().from(events).where(eq(events.id, eventId)).limit(1);
  if (!event) {
    return NextResponse.json({ error: "Događaj nije pronađen" }, { status: 404 });
  }
  if (event.eventDate >= new Date()) {
    return NextResponse.json({ error: "Kolo još nije odigrano" }, { status: 422 });
  }

  try {
    const run = await startAnalysis(eventId);
    if (run.status !== "PENDING_REVIEW") {
      return NextResponse.json({ error: "Agent nije vratio nacrt za pregled" }, { status: 502 });
    }
    await saveDrafts(eventId, run);
    return NextResponse.json({ pending: await loadReportGroup(eventId, "PENDING_REVIEW", true) });
  } catch (error) {
    if (error instanceof AgentError) {
      return NextResponse.json({ error: error.message }, { status: error.status });
    }
    console.error("Analysis error:", error);
    return NextResponse.json({ error: "Greška pri pokretanju analize" }, { status: 500 });
  }
}
