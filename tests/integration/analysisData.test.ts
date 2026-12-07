import { describe, it, expect } from "vitest";
import { db } from "@/db";
import { events } from "@/db/schema";
import { asc, lt } from "drizzle-orm";
import { buildAnalysisBundle, teamHistory } from "@/lib/analysisData";

describe("buildAnalysisBundle", () => {
  it("vraća samo kola do zaključno sa traženim, sa poenima po kategorijama", async () => {
    const played = await db.select().from(events).where(lt(events.eventDate, new Date())).orderBy(asc(events.eventDate));
    const target = played[played.length - 1];
    const bundle = await buildAnalysisBundle(target.id);

    expect(bundle).not.toBeNull();
    expect(bundle!.event.id).toBe(target.id);
    expect(bundle!.events[bundle!.events.length - 1].id).toBe(target.id);
    expect(bundle!.events).toHaveLength(played.length);
    expect(bundle!.categories).toHaveLength(6);
    for (const result of bundle!.events[0].results) {
      expect(Object.values(result.points).reduce((a, b) => a + b, 0)).toBe(result.total);
    }

    const history = teamHistory(bundle!, bundle!.teams[0].id);
    expect(history.appearances.length).toBeGreaterThan(0);
    expect(history.appearances.every((a) => a.rank >= 1 && a.rank <= a.teams_in_event)).toBe(true);
  });

  it("vraća null za nepostojeće kolo i za kolo bez rezultata", async () => {
    expect(await buildAnalysisBundle(-1)).toBeNull();
    const [upcoming] = await db.select().from(events).orderBy(asc(events.eventDate)).then((rows) => rows.slice(-1));
    expect(await buildAnalysisBundle(upcoming.id)).toBeNull();
  });
});
