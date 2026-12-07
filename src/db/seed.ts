import "dotenv/config";
import {
  users,
  teams,
  teamJoinRequests,
  leagues,
  seasons,
  events,
  eventRegistrations,
  eventResults,
  eventRounds,
  roundResults,
  reports,
} from "./schema";
import { db } from "./index";
import bcrypt from "bcryptjs";
// Podaci lige se dele sa agentskim servisom (agent-service/fixtures/league.json).
import leagueData from "../../agent-service/fixtures/league.json";

type FixtureEvent = {
  key: string;
  season: string;
  number: number;
  name: string;
  theme: string;
  location: string;
  date: string;
  price: string;
  capacity: number;
  results: { team: string; points: number[] }[];
};

const DAY = 24 * 60 * 60 * 1000;

async function main() {
  console.log("🚀 Pokretanje seed procesa...");

  const hash = await bcrypt.hash("admin", 10);

  await db.transaction(async (tx) => {
    console.log("🗑️  Brisanje postojećih podataka...");

    await tx.delete(reports);
    await tx.delete(roundResults);
    await tx.delete(eventRounds);
    await tx.delete(eventResults);
    await tx.delete(eventRegistrations);
    await tx.delete(teamJoinRequests);
    await tx.delete(events);
    await tx.delete(seasons);
    await tx.delete(users);
    await tx.delete(teams);
    await tx.delete(leagues);

    console.log("✅ Svi podaci su obrisani!");

    const insertedLeagues = await tx
      .insert(leagues)
      .values([
        { name: leagueData.league.name },
        { name: "Studentska Kviz Liga" },
      ])
      .returning();

    const insertedSeasons = await tx
      .insert(seasons)
      .values(
        leagueData.seasons.map((season) => ({
          leagueId: insertedLeagues[0].id,
          name: season.name,
          isActive: season.is_active,
        })),
      )
      .returning();
    const seasonIdByKey = new Map(
      leagueData.seasons.map((season, i) => [season.key, insertedSeasons[i].id]),
    );

    const insertedTeams = await tx
      .insert(teams)
      .values(
        leagueData.teams.map((team) => ({
          name: team.name,
          leagueId: insertedLeagues[0].id,
        })),
      )
      .returning();
    const teamIdByKey = new Map(
      leagueData.teams.map((team, i) => [team.key, insertedTeams[i].id]),
    );

    console.log("✅ Timovi su uspešno uneti!");

    const insertedUsers = await tx
      .insert(users)
      .values([
        {
          email: "admin@example.com",
          passwordHash: hash,
          name: "Marko Administrator",
          role: "ADMIN",
          captain: false,
        },
        {
          email: "organizator@example.com",
          passwordHash: hash,
          name: "Jelena Organizator",
          role: "ORGANIZER",
          captain: false,
        },
        {
          email: "nikola@example.com",
          passwordHash: hash,
          name: "Nikola Petrović",
          role: "PLAYER",
          teamId: insertedTeams[0].id,
          captain: true,
        },
        {
          email: "milica@example.com",
          passwordHash: hash,
          name: "Milica Jovanović",
          role: "PLAYER",
          teamId: insertedTeams[0].id,
          captain: false,
        },
        {
          email: "stefan@example.com",
          passwordHash: hash,
          name: "Stefan Đorđević",
          role: "PLAYER",
          teamId: insertedTeams[0].id,
          captain: false,
        },
        {
          email: "ana@example.com",
          passwordHash: hash,
          name: "Ana Ilić",
          role: "PLAYER",
          teamId: insertedTeams[1].id,
          captain: true,
        },
        {
          email: "dušan@example.com",
          passwordHash: hash,
          name: "Dušan Lukić",
          role: "PLAYER",
          teamId: insertedTeams[1].id,
          captain: false,
        },
        {
          email: "jovana@example.com",
          passwordHash: hash,
          name: "Jovana Kostić",
          role: "PLAYER",
          teamId: insertedTeams[2].id,
          captain: true,
        },
        {
          email: "marko@example.com",
          passwordHash: hash,
          name: "Marko Savić",
          role: "PLAYER",
          teamId: insertedTeams[3].id,
          captain: true,
        },
        {
          email: "ivana@example.com",
          passwordHash: hash,
          name: "Ivana Pavlović",
          role: "PLAYER",
          teamId: insertedTeams[4].id,
          captain: true,
        },
        {
          email: "petar@example.com",
          passwordHash: hash,
          name: "Petar Nikolić",
          role: "PLAYER",
          teamId: insertedTeams[5].id,
          captain: true,
        },
        {
          email: "luka@example.com",
          passwordHash: hash,
          name: "Luka Matić",
          role: "PLAYER",
          captain: false,
        },
      ])
      .returning();

    console.log("✅ Korisnici su uspešno uneti!");

    // odigrana kola sa rundama i poenima
    for (const event of leagueData.events as FixtureEvent[]) {
      const [insertedEvent] = await tx
        .insert(events)
        .values({
          seasonId: seasonIdByKey.get(event.season)!,
          name: event.name,
          theme: event.theme,
          location: event.location,
          eventDate: new Date(event.date),
          capacity: event.capacity,
          price: event.price,
        })
        .returning();

      const insertedRounds = await tx
        .insert(eventRounds)
        .values(
          leagueData.categories.map((category, i) => ({
            eventId: insertedEvent.id,
            roundNumber: i + 1,
            category,
            maxPoints: leagueData.max_points_per_round,
          })),
        )
        .returning();

      await tx.insert(roundResults).values(
        event.results.flatMap((result) =>
          result.points.map((points, i) => ({
            roundId: insertedRounds[i].id,
            teamId: teamIdByKey.get(result.team)!,
            points,
          })),
        ),
      );

      await tx.insert(eventResults).values(
        event.results.map((result) => ({
          eventId: insertedEvent.id,
          teamId: teamIdByKey.get(result.team)!,
          points: result.points.reduce((sum, p) => sum + p, 0),
        })),
      );
    }

    // dva predstojeća kola
    const activeSeason = leagueData.seasons.find((season) => season.is_active)!;
    const upcoming = await tx
      .insert(events)
      .values([
        {
          seasonId: seasonIdByKey.get(activeSeason.key)!,
          name: "Novogodišnje zagrevanje",
          theme: "Opšte znanje",
          location: "Kafana Druga kuća",
          eventDate: new Date(Date.now() + 14 * DAY),
          capacity: 40,
          price: "500",
        },
        {
          seasonId: seasonIdByKey.get(activeSeason.key)!,
          name: "Filmsko veče",
          theme: "Domaća i strana kinematografija",
          location: "Pub Lazino Tele",
          eventDate: new Date(Date.now() + 28 * DAY),
          capacity: 30,
          price: "800",
        },
      ])
      .returning();

    await tx.insert(eventRegistrations).values([
      { eventId: upcoming[0].id, teamId: insertedTeams[0].id },
      { eventId: upcoming[0].id, teamId: insertedTeams[1].id },
      { eventId: upcoming[1].id, teamId: insertedTeams[2].id },
    ]);

    console.log(
      `✅ Uneto ${leagueData.events.length} odigranih i ${upcoming.length} predstojeća kola!`,
    );
    console.log("🎉 Sve tabele su uspešno popunjene!");
  });
}

main()
  .then(() => {
    console.log("✅ Seed završen uspešno.");
    process.exit(0);
  })
  .catch((err) => {
    console.error("❌ Greška tokom seedovanja:", err);
    process.exit(1);
  });