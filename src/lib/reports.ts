import { db } from "@/db";
import { reports, teams } from "@/db/schema";
import type { AgentRun } from "@/lib/agent";
import { and, asc, eq, inArray, isNull, ne } from "drizzle-orm";

export type ReportStatus = "PENDING_REVIEW" | "PUBLISHED" | "REJECTED";

export type ReportDto = {
  id: number;
  eventId: number;
  teamId: number | null;
  teamName: string | null;
  type: "GENERAL" | "TEAM";
  content: string;
  status: ReportStatus;
  threadId: string;
  createdAt: Date;
  publishedAt: Date | null;
};

export type PublishPayload = {
  thread_id: string;
  general_report: string;
  team_reports: { team_id: number; content: string }[];
};

const columns = {
  id: reports.id,
  eventId: reports.eventId,
  teamId: reports.teamId,
  teamName: teams.name,
  type: reports.type,
  content: reports.content,
  status: reports.status,
  threadId: reports.threadId,
  createdAt: reports.createdAt,
  publishedAt: reports.publishedAt,
};

/** Izveštaji kola u datom statusu: prvo opšti, zatim timski. */
export async function loadReports(eventId: number, status: ReportStatus): Promise<ReportDto[]> {
  return db
    .select(columns)
    .from(reports)
    .leftJoin(teams, eq(reports.teamId, teams.id))
    .where(and(eq(reports.eventId, eventId), eq(reports.status, status)))
    .orderBy(asc(reports.type), asc(teams.name));
}

/** Čuva nove nacrte i uklanja prethodne nacrte i odbijene izveštaje kola. */
export async function saveDrafts(eventId: number, run: AgentRun): Promise<void> {
  await db.transaction(async (tx) => {
    await tx
      .delete(reports)
      .where(and(eq(reports.eventId, eventId), inArray(reports.status, ["PENDING_REVIEW", "REJECTED"])));
    await tx.insert(reports).values([
      {
        eventId,
        teamId: null,
        type: "GENERAL" as const,
        content: run.general_report,
        metrics: { metrics: run.metrics, insights: run.insights, issues: run.issues, stats: run.stats },
        threadId: run.thread_id,
      },
      ...run.team_reports.map((report) => ({
        eventId,
        teamId: report.team_id,
        type: "TEAM" as const,
        content: report.content,
        threadId: run.thread_id,
      })),
    ]);
  });
}

/** Ažurira nacrte posle izmene po komentaru organizatora. */
export async function applyRevision(eventId: number, run: AgentRun, comment: string): Promise<void> {
  await db.transaction(async (tx) => {
    await tx
      .update(reports)
      .set({
        content: run.general_report,
        reviewerComment: comment,
        metrics: { metrics: run.metrics, insights: run.insights, issues: run.issues, stats: run.stats },
      })
      .where(and(eq(reports.eventId, eventId), eq(reports.threadId, run.thread_id), isNull(reports.teamId)));
    for (const report of run.team_reports) {
      await tx
        .update(reports)
        .set({ content: report.content })
        .where(
          and(eq(reports.eventId, eventId), eq(reports.threadId, run.thread_id), eq(reports.teamId, report.team_id)),
        );
    }
  });
}

export async function markRejected(eventId: number, threadId: string, comment: string): Promise<void> {
  await db
    .update(reports)
    .set({ status: "REJECTED", reviewerComment: comment || null })
    .where(and(eq(reports.eventId, eventId), eq(reports.threadId, threadId)));
}

/** Objavljuje odobrene izveštaje i uklanja ranije objavljenu analizu istog kola. */
export async function publishReports(eventId: number, payload: PublishPayload): Promise<number> {
  return db.transaction(async (tx) => {
    const now = new Date();
    const published = await tx
      .update(reports)
      .set({ content: payload.general_report, status: "PUBLISHED", publishedAt: now })
      .where(and(eq(reports.eventId, eventId), eq(reports.threadId, payload.thread_id), isNull(reports.teamId)))
      .returning({ id: reports.id });
    if (published.length === 0) return 0; // nepoznat thread — ništa ne diramo

    for (const report of payload.team_reports) {
      await tx
        .update(reports)
        .set({ content: report.content, status: "PUBLISHED", publishedAt: now })
        .where(
          and(eq(reports.eventId, eventId), eq(reports.threadId, payload.thread_id), eq(reports.teamId, report.team_id)),
        );
    }
    await tx.delete(reports).where(and(eq(reports.eventId, eventId), ne(reports.threadId, payload.thread_id)));
    return published.length + payload.team_reports.length;
  });
}

export type AnalysisMeta = {
  insights: AgentRun["insights"];
  issues: AgentRun["issues"];
  stats: AgentRun["stats"];
};

export type ReportGroup = {
  general: ReportDto;
  teams: ReportDto[];
  meta: AnalysisMeta | null;
};

/** Opšti i timski izveštaji kola u jednom statusu, ili null. */
export async function loadReportGroup(eventId: number, status: ReportStatus, withMeta: boolean): Promise<ReportGroup | null> {
  const rows = await loadReports(eventId, status);
  const general = rows.find((row) => row.type === "GENERAL");
  if (!general) return null;
  let meta: AnalysisMeta | null = null;
  if (withMeta) {
    const [row] = await db.select({ metrics: reports.metrics }).from(reports).where(eq(reports.id, general.id));
    const stored = row?.metrics as Partial<AnalysisMeta> | null;
    if (stored?.stats) {
      meta = { insights: stored.insights ?? [], issues: stored.issues ?? [], stats: stored.stats };
    }
  }
  return { general, teams: rows.filter((row) => row.type === "TEAM"), meta };
}
