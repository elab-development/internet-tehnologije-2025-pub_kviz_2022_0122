import {
  pgTable,
  serial,
  varchar,
  text,
  timestamp,
  pgEnum,
  integer,
  boolean,
  jsonb,
  unique,
} from "drizzle-orm/pg-core";

export const userRoleEnum = pgEnum("user_role", [
  "PLAYER",
  "ORGANIZER",
  "ADMIN",
]);

export const teams = pgTable("teams", {
  id: serial("id").primaryKey(),
  name: varchar("name", { length: 100 }).notNull(),
  createdAt: timestamp("created_at").defaultNow().notNull(),
  leagueId: integer("league_id")
    .notNull()
    .references(() => leagues.id),
});

export const users = pgTable("users", {
  id: serial("id").primaryKey(),
  email: varchar("email", { length: 255 }).notNull().unique(),
  passwordHash: text("password_hash").notNull(),
  name: varchar("name", { length: 100 }).notNull(),
  role: userRoleEnum("role").notNull(),
  createdAt: timestamp("created_at").defaultNow().notNull(),
  teamId: integer("team_id").references(() => teams.id),
  captain: boolean("captain").notNull().default(false),
});

export const leagues = pgTable("leagues", {
  id: serial("id").primaryKey(),
  name: varchar("name", { length: 100 }).notNull(),
});

export const seasons = pgTable("seasons", {
  id: serial("id").primaryKey(),
  leagueId: integer("league_id")
    .notNull()
    .references(() => leagues.id),
  name: varchar("name", { length: 100 }).notNull(),
  isActive: boolean("is_active").default(true).notNull(),
});

import { numeric, primaryKey } from "drizzle-orm/pg-core";

export const events = pgTable("events", {
  id: serial("id").primaryKey(),
  seasonId: integer("season_id")
    .notNull()
    .references(() => seasons.id),
  name: varchar("name", { length: 150 }).notNull(),
  theme: varchar("theme", { length: 150 }),
  location: varchar("location", { length: 150 }).notNull(),
  eventDate: timestamp("event_date").notNull(),
  price: numeric("price", { precision: 10, scale: 2 }).notNull().default("0"),
  capacity: integer("capacity").notNull(),
});

export const eventRegistrations = pgTable(
  "event_registrations",
  {
    eventId: integer("event_id")
      .notNull()
      .references(() => events.id),
    teamId: integer("team_id")
      .notNull()
      .references(() => teams.id),
    registeredAt: timestamp("registered_at").defaultNow().notNull(),
  },
  (t) => ({
    pk: primaryKey({ columns: [t.eventId, t.teamId] }),
  }),
);

export const eventResults = pgTable("event_results", {
  id: serial("id").primaryKey(),
  eventId: integer("event_id")
    .notNull()
    .references(() => events.id),
  teamId: integer("team_id")
    .notNull()
    .references(() => teams.id),
  points: integer("points").notNull(),
});

export const teamJoinRequests = pgTable(
  "team_join_requests",
  {
    teamId: integer("team_id")
      .notNull()
      .references(() => teams.id),
    userId: integer("user_id")
      .notNull()
      .references(() => users.id),
    createdAt: timestamp("created_at").defaultNow().notNull(),
  },
  (t) => ({
    pk: primaryKey({ columns: [t.teamId, t.userId] }),
  }),
);

// Runde kola i poeni timova po rundama (event_results.points ostaje ukupan zbir)

export const eventRounds = pgTable(
  "event_rounds",
  {
    id: serial("id").primaryKey(),
    eventId: integer("event_id")
      .notNull()
      .references(() => events.id, { onDelete: "cascade" }),
    roundNumber: integer("round_number").notNull(),
    category: varchar("category", { length: 100 }).notNull(),
    maxPoints: integer("max_points").notNull().default(10),
  },
  (t) => ({
    uniqueRound: unique().on(t.eventId, t.roundNumber),
  }),
);

export const roundResults = pgTable(
  "round_results",
  {
    id: serial("id").primaryKey(),
    roundId: integer("round_id")
      .notNull()
      .references(() => eventRounds.id, { onDelete: "cascade" }),
    teamId: integer("team_id")
      .notNull()
      .references(() => teams.id),
    points: integer("points").notNull(),
  },
  (t) => ({
    uniqueTeamRound: unique().on(t.roundId, t.teamId),
  }),
);

// Izveštaji koje generiše AI agent

export const reportTypeEnum = pgEnum("report_type", ["GENERAL", "TEAM"]);
export const reportStatusEnum = pgEnum("report_status", [
  "PENDING_REVIEW",
  "PUBLISHED",
  "REJECTED",
]);

export const reports = pgTable("reports", {
  id: serial("id").primaryKey(),
  eventId: integer("event_id")
    .notNull()
    .references(() => events.id, { onDelete: "cascade" }),
  // null za opšti izveštaj kola
  teamId: integer("team_id").references(() => teams.id),
  type: reportTypeEnum("type").notNull(),
  content: text("content").notNull(),
  metrics: jsonb("metrics"),
  status: reportStatusEnum("status").notNull().default("PENDING_REVIEW"),
  threadId: varchar("thread_id", { length: 100 }).notNull(),
  reviewerComment: text("reviewer_comment"),
  createdAt: timestamp("created_at").defaultNow().notNull(),
  publishedAt: timestamp("published_at"),
});
