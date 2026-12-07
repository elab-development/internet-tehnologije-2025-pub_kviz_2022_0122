import { NextResponse } from "next/server";
import { buildAnalysisBundle, teamHistory } from "@/lib/analysisData";
import { hasValidServiceKey } from "@/lib/serviceAuth";

/**
 * @swagger
 * /internal/teams/{teamId}/history:
 *   get:
 *     tags: [Internal]
 *     summary: Istorija nastupa tima (samo za agent-servis)
 *     description: Nastupi tima do zaključno sa kolom untilEventId — alat get_team_history AI agenta.
 *     security:
 *       - serviceKey: []
 *     parameters:
 *       - name: teamId
 *         in: path
 *         required: true
 *         schema:
 *           type: integer
 *       - name: untilEventId
 *         in: query
 *         required: true
 *         schema:
 *           type: integer
 *     responses:
 *       200:
 *         description: Lista nastupa
 *       401:
 *         description: Neispravan servisni ključ
 *       422:
 *         description: Neispravni parametri
 */
export async function GET(request: Request, { params }: { params: Promise<{ teamId: string }> }) {
  if (!hasValidServiceKey(request)) {
    return NextResponse.json({ error: "Neispravan servisni ključ" }, { status: 401 });
  }
  const teamId = parseInt((await params).teamId, 10);
  const untilEventId = parseInt(new URL(request.url).searchParams.get("untilEventId") ?? "", 10);
  const bundle = Number.isNaN(teamId) || Number.isNaN(untilEventId) ? null : await buildAnalysisBundle(untilEventId);
  if (!bundle) {
    return NextResponse.json({ error: "Neispravni parametri" }, { status: 422 });
  }
  return NextResponse.json(teamHistory(bundle, teamId));
}
