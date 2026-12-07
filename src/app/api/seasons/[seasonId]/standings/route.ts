import { db } from "@/db";
import { eventResults, teams, events, leagues, seasons } from "@/db/schema";
import { NextResponse } from "next/server";
import { eq, inArray, asc, desc, sum, sql, and, isNull } from "drizzle-orm";

/**
 * @swagger
 * /seasons/{seasonId}/standings:
 *   get:
 *     tags: [Leagues]
 *     summary: Dohvati tabelu sezone
 *     description: Vraća trenutnu tabelu za određenu sezonu
 *     parameters:
 *       - name: seasonId
 *         in: path
 *         description: ID sezone
 *         required: true
 *         schema:
 *           type: integer
 *     responses:
 *       200:
 *         description: Tabela sezone
 *         content:
 *           application/json:
 *             schema:
 *               type: array
 *               items:
 *                 $ref: '#/components/schemas/Standing'
 *       500:
 *         description: Greška na serveru
 *         content:
 *           application/json:
 *             schema:
 *               $ref: '#/components/schemas/Error'
 */
export async function GET(
  req: Request,
  { params }: { params: Promise<{ seasonId: string }> },
) {
  try {
    const { seasonId: seasonIdStr } = await params;
    const seasonIdREQ = parseInt(seasonIdStr);

    // uslovi su u JOIN-u da bi timovi bez rezultata ostali u tabeli sa 0 poena
    const results = await db
      .select({
        totalPoints: sql<number>`coalesce(sum(${eventResults.points}), 0)::int`,
        teamId: teams.id,
        teamName: teams.name,
      })
      .from(teams)
      .innerJoin(
        seasons,
        and(eq(seasons.leagueId, teams.leagueId), eq(seasons.id, seasonIdREQ)),
      )
      .leftJoin(events, eq(events.seasonId, seasons.id))
      .leftJoin(
        eventResults,
        and(
          eq(eventResults.eventId, events.id),
          eq(eventResults.teamId, teams.id),
        ),
      )
      .groupBy(teams.id, teams.name)
      .orderBy(desc(sql`coalesce(sum(${eventResults.points}), 0)`), asc(teams.name));

    return NextResponse.json(results, { status: 200 });
  } catch (error) {
    console.error("Error fetching season standings:", error);
    return NextResponse.json(
      { error: "Greška pri dohvatanju tabele" },
      { status: 500 },
    );
  }
}
