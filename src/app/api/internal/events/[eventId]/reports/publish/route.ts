import { NextResponse } from "next/server";
import { z } from "zod";
import { publishReports } from "@/lib/reports";
import { hasValidServiceKey } from "@/lib/serviceAuth";

const bodySchema = z.object({
  thread_id: z.string().min(1),
  general_report: z.string().min(1),
  team_reports: z.array(z.object({ team_id: z.number().int(), content: z.string().min(1) })),
});

/**
 * @swagger
 * /internal/events/{eventId}/reports/publish:
 *   post:
 *     tags: [Internal]
 *     summary: Objava odobrenih izveštaja (samo za agent-servis)
 *     description: Poslednji korak grafa (finalize). Izveštaji tog izvršavanja postaju PUBLISHED i vidljivi na sajtu.
 *     security:
 *       - serviceKey: []
 *     parameters:
 *       - name: eventId
 *         in: path
 *         required: true
 *         schema:
 *           type: integer
 *     responses:
 *       200:
 *         description: Broj objavljenih izveštaja
 *       401:
 *         description: Neispravan servisni ključ
 *       404:
 *         description: Ne postoje nacrti za dato izvršavanje
 */
export async function POST(request: Request, { params }: { params: Promise<{ eventId: string }> }) {
  if (!hasValidServiceKey(request)) {
    return NextResponse.json({ error: "Neispravan servisni ključ" }, { status: 401 });
  }
  const eventId = parseInt((await params).eventId, 10);
  const body = bodySchema.safeParse(await request.json().catch(() => null));
  if (Number.isNaN(eventId) || !body.success) {
    return NextResponse.json({ error: "Neispravno telo zahteva" }, { status: 422 });
  }
  const published = await publishReports(eventId, body.data);
  if (published === 0) {
    return NextResponse.json({ error: "Ne postoje nacrti za dato izvršavanje" }, { status: 404 });
  }
  return NextResponse.json({ published, target: `/events/${eventId}` });
}
