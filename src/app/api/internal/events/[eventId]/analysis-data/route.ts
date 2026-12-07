import { NextResponse } from "next/server";
import { buildAnalysisBundle } from "@/lib/analysisData";
import { hasValidServiceKey } from "@/lib/serviceAuth";

/**
 * @swagger
 * /internal/events/{eventId}/analysis-data:
 *   get:
 *     tags: [Internal]
 *     summary: Podaci za AI analizu kola (samo za agent-servis)
 *     description: Vraća sva kola lige do zaključno sa traženim, sa poenima po rundama. Zaštićeno zaglavljem X-Service-Key.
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
 *         description: Podaci za analizu
 *       401:
 *         description: Neispravan servisni ključ
 *       422:
 *         description: Kolo ne postoji ili nema unete poene po rundama
 */
export async function GET(request: Request, { params }: { params: Promise<{ eventId: string }> }) {
  if (!hasValidServiceKey(request)) {
    return NextResponse.json({ error: "Neispravan servisni ključ" }, { status: 401 });
  }
  const eventId = parseInt((await params).eventId, 10);
  const bundle = Number.isNaN(eventId) ? null : await buildAnalysisBundle(eventId);
  if (!bundle) {
    return NextResponse.json({ error: "Kolo ne postoji ili nema unete poene po rundama" }, { status: 422 });
  }
  return NextResponse.json(bundle);
}
