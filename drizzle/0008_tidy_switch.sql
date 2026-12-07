CREATE TYPE "public"."report_status" AS ENUM('PENDING_REVIEW', 'PUBLISHED', 'REJECTED');--> statement-breakpoint
CREATE TYPE "public"."report_type" AS ENUM('GENERAL', 'TEAM');--> statement-breakpoint
CREATE TABLE "event_rounds" (
	"id" serial PRIMARY KEY NOT NULL,
	"event_id" integer NOT NULL,
	"round_number" integer NOT NULL,
	"category" varchar(100) NOT NULL,
	"max_points" integer DEFAULT 10 NOT NULL,
	CONSTRAINT "event_rounds_event_id_round_number_unique" UNIQUE("event_id","round_number")
);
--> statement-breakpoint
CREATE TABLE "reports" (
	"id" serial PRIMARY KEY NOT NULL,
	"event_id" integer NOT NULL,
	"team_id" integer,
	"type" "report_type" NOT NULL,
	"content" text NOT NULL,
	"metrics" jsonb,
	"status" "report_status" DEFAULT 'PENDING_REVIEW' NOT NULL,
	"thread_id" varchar(100) NOT NULL,
	"reviewer_comment" text,
	"created_at" timestamp DEFAULT now() NOT NULL,
	"published_at" timestamp
);
--> statement-breakpoint
CREATE TABLE "round_results" (
	"id" serial PRIMARY KEY NOT NULL,
	"round_id" integer NOT NULL,
	"team_id" integer NOT NULL,
	"points" integer NOT NULL,
	CONSTRAINT "round_results_round_id_team_id_unique" UNIQUE("round_id","team_id")
);
--> statement-breakpoint
ALTER TABLE "event_rounds" ADD CONSTRAINT "event_rounds_event_id_events_id_fk" FOREIGN KEY ("event_id") REFERENCES "public"."events"("id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
ALTER TABLE "reports" ADD CONSTRAINT "reports_event_id_events_id_fk" FOREIGN KEY ("event_id") REFERENCES "public"."events"("id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
ALTER TABLE "reports" ADD CONSTRAINT "reports_team_id_teams_id_fk" FOREIGN KEY ("team_id") REFERENCES "public"."teams"("id") ON DELETE no action ON UPDATE no action;--> statement-breakpoint
ALTER TABLE "round_results" ADD CONSTRAINT "round_results_round_id_event_rounds_id_fk" FOREIGN KEY ("round_id") REFERENCES "public"."event_rounds"("id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
ALTER TABLE "round_results" ADD CONSTRAINT "round_results_team_id_teams_id_fk" FOREIGN KEY ("team_id") REFERENCES "public"."teams"("id") ON DELETE no action ON UPDATE no action;