import { NextResponse } from "next/server";
import { z } from "zod";
import { AgentError, resumeAnalysis } from "@/lib/agent";
import { applyRevision, loadReportGroup, markRejected } from "@/lib/reports";
import { getSessionUser, isOrganizer } from "@/lib/session";

export const maxDuration = 300;

const bodySchema = z
  .object({
    action: z.enum(["approve", "revise", "reject"]),
    comment: z.string().trim().max(1000).default(""),
    // "general", "all" ili ID tima
    target: z.string().trim().max(20).default("general"),
  })
  .refine((body) => body.action !== "revise" || body.comment.length > 0, {
    message: "Za izmenu je potreban komentar",
  });

/**
 * @swagger
 * /events/{eventId}/analysis/review:
 *   post:
 *     tags: [Analysis]
 *     summary: Odluka organizatora o nacrtu AI analize
 *     description: >
 *       approve — agent objavljuje izveštaje; revise — agent prepravlja nacrt prema komentaru i vraća ga na pregled;
 *       reject — nacrt se odbacuje. Odluka nastavlja pauziran graf u agent-servisu.
 *     security:
 *       - cookieAuth: []
 *     parameters:
 *       - name: eventId
 *         in: path
 *         required: true
 *         schema:
 *           type: integer
 *     requestBody:
 *       required: true
 *       content:
 *         application/json:
 *           schema:
 *             type: object
 *             required: [action]
 *             properties:
 *               action:
 *                 type: string
 *                 enum: [approve, revise, reject]
 *               comment:
 *                 type: string
 *               target:
 *                 type: string
 *                 example: general
 *     responses:
 *       200:
 *         description: Novo stanje izveštaja kola
 *       400:
 *         description: Neispravno telo zahteva
 *       401:
 *         description: Korisnik nije ulogovan
 *       403:
 *         description: Samo organizatori i administratori mogu pregledati nacrt
 *       404:
 *         description: Nema nacrta koji čeka pregled
 *       502:
 *         description: AI servis nije dostupan
 */
export async function POST(request: Request, { params }: { params: Promise<{ eventId: string }> }) {
  const user = await getSessionUser();
  if (!user) {
    return NextResponse.json({ error: "Niste ulogovani" }, { status: 401 });
  }
  if (!isOrganizer(user)) {
    return NextResponse.json({ error: "Samo organizatori i administratori mogu pregledati nacrt" }, { status: 403 });
  }
  const eventId = parseInt((await params).eventId, 10);
  const body = bodySchema.safeParse(await request.json().catch(() => null));
  if (Number.isNaN(eventId) || !body.success) {
    const message = body.success ? "Nevalidan ID događaja" : body.error.issues[0]?.message;
    return NextResponse.json({ error: message ?? "Neispravno telo zahteva" }, { status: 400 });
  }
  const draft = await loadReportGroup(eventId, "PENDING_REVIEW", false);
  if (!draft) {
    return NextResponse.json({ error: "Nema nacrta koji čeka pregled" }, { status: 404 });
  }

  const { action, comment, target } = body.data;
  try {
    const run = await resumeAnalysis(draft.general.threadId, { action, comment, target });
    if (action === "revise") {
      await applyRevision(eventId, run, comment);
    } else if (action === "reject") {
      await markRejected(eventId, draft.general.threadId, comment);
    }
    // pri odobravanju objavu radi agent preko interne rute
    return NextResponse.json({
      status: run.status,
      published: await loadReportGroup(eventId, "PUBLISHED", false),
      pending: await loadReportGroup(eventId, "PENDING_REVIEW", true),
    });
  } catch (error) {
    if (error instanceof AgentError) {
      return NextResponse.json({ error: error.message }, { status: error.status });
    }
    console.error("Review error:", error);
    return NextResponse.json({ error: "Greška pri obradi odluke" }, { status: 500 });
  }
}
