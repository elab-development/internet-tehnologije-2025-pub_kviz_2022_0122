import { db } from "@/db";
import { eventRounds, events, roundResults, seasons, teams } from "@/db/schema";
import { and, asc, eq, inArray, lte } from "drizzle-orm";

/** Podaci koje agent dobija za analizu jednog kola. */
export type AnalysisBundle = {
  event: BundleEventInfo;
  categories: string[];
  max_points_per_round: number;
  teams: { id: number; name: string }[];
  events: (BundleEventInfo & { results: BundleResult[] })[];
};

type BundleEventInfo = {
  id: number;
  name: string;
  theme: string | null;
  date: string;
  season_id: number;
  season_name: string;
  number: number;
};

type BundleResult = { team_id: number; points: Record<string, number>; total: number };

/** Sva kola lige do zadatog kola, sa poenima po rundama; null ako kolo nema unete runde. */
export async function buildAnalysisBundle(eventId: number): Promise<AnalysisBundle | null> {
  const [target] = await db
    .select({ id: events.id, eventDate: events.eventDate, leagueId: seasons.leagueId })
    .from(events)
    .innerJoin(seasons, eq(events.seasonId, seasons.id))
    .where(eq(events.id, eventId))
    .limit(1);
  if (!target) return null;

  const history = await db
    .select({
      id: events.id,
      name: events.name,
      theme: events.theme,
      eventDate: events.eventDate,
      seasonId: seasons.id,
      seasonName: seasons.name,
    })
    .from(events)
    .innerJoin(seasons, eq(events.seasonId, seasons.id))
    .where(and(eq(seasons.leagueId, target.leagueId), lte(events.eventDate, target.eventDate)))
    .orderBy(asc(events.eventDate), asc(events.id));

  const rows = await db
    .select({
      eventId: eventRounds.eventId,
      roundNumber: eventRounds.roundNumber,
      category: eventRounds.category,
      maxPoints: eventRounds.maxPoints,
      teamId: roundResults.teamId,
      points: roundResults.points,
    })
    .from(roundResults)
    .innerJoin(eventRounds, eq(roundResults.roundId, eventRounds.id))
    .where(inArray(eventRounds.eventId, history.map((e) => e.id)))
    .orderBy(asc(eventRounds.eventId), asc(eventRounds.roundNumber));

  const byEvent = new Map<number, Map<number, Record<string, number>>>();
  const categories: string[] = [];
  let maxPoints = 10;
  for (const row of rows) {
    if (!byEvent.has(row.eventId)) byEvent.set(row.eventId, new Map());
    const byTeam = byEvent.get(row.eventId)!;
    if (!byTeam.has(row.teamId)) byTeam.set(row.teamId, {});
    byTeam.get(row.teamId)![row.category] = row.points;
    if (row.eventId === eventId) {
      if (!categories.includes(row.category)) categories.push(row.category);
      maxPoints = row.maxPoints;
    }
  }
  if (!byEvent.has(eventId)) return null;

  const numberInSeason = new Map<number, number>();
  const bundleEvents = history
    .filter((e) => byEvent.has(e.id)) // kola bez poena po rundama se preskaču
    .map((e) => {
      const number = (numberInSeason.get(e.seasonId) ?? 0) + 1;
      numberInSeason.set(e.seasonId, number);
      return {
        id: e.id,
        name: e.name,
        theme: e.theme,
        date: e.eventDate.toISOString(),
        season_id: e.seasonId,
        season_name: e.seasonName,
        number,
        results: [...byEvent.get(e.id)!.entries()].map(([teamId, points]) => ({
          team_id: teamId,
          points,
          total: Object.values(points).reduce((sum, p) => sum + p, 0),
        })),
      };
    });

  const leagueTeams = await db
    .select({ id: teams.id, name: teams.name })
    .from(teams)
    .where(eq(teams.leagueId, target.leagueId))
    .orderBy(asc(teams.id));

  const { results: _results, ...eventInfo } = bundleEvents[bundleEvents.length - 1];
  return {
    event: eventInfo,
    categories,
    max_points_per_round: maxPoints,
    teams: leagueTeams,
    events: bundleEvents,
  };
}

/** Nastupi jednog tima po kolima. */
export function teamHistory(bundle: AnalysisBundle, teamId: number) {
  const appearances = bundle.events.flatMap((event) => {
    const own = event.results.find((r) => r.team_id === teamId);
    if (!own) return [];
    return [
      {
        event_id: event.id,
        event_name: event.name,
        date: event.date,
        season_name: event.season_name,
        number: event.number,
        total: own.total,
        rank: 1 + event.results.filter((r) => r.total > own.total).length,
        teams_in_event: event.results.length,
        points: own.points,
      },
    ];
  });
  return { team: bundle.teams.find((t) => t.id === teamId) ?? null, appearances };
}
