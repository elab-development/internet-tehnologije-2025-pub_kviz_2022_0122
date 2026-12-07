"use client";

import { useCallback, useEffect, useState } from "react";
import type { EventReports, ReportGroup, ReportItem } from "@/constants/types";
import Button from "../Button";
import Markdown from "../Markdown";

const INSIGHT_LABELS: Record<string, string> = {
  RISING: "Napredak",
  FORM_DROP: "Pad forme",
  SURPRISE_POS: "Pozitivno iznenađenje",
  SURPRISE_NEG: "Negativno iznenađenje",
  SPECIALIST: "Najjača kategorija",
  WEAK_CATEGORY: "Najslabija kategorija",
  RECORD: "Lični rekord",
  NEWCOMER: "Prvi nastup",
  OTHER: "Zapažanje",
};

type Busy = null | "generate" | "approve" | "revise" | "reject";

function TeamReportList({ reports, title }: { reports: ReportItem[]; title: string }) {
  const [openId, setOpenId] = useState<number | null>(null);
  if (reports.length === 0) return null;
  return (
    <div className="mt-6">
      <h4 className="text-lg font-semibold text-white mb-3">{title}</h4>
      <div className="space-y-2">
        {reports.map((report) => (
          <div key={report.id} className="bg-white/5 border border-white/15 rounded-lg">
            <button
              type="button"
              onClick={() => setOpenId(openId === report.id ? null : report.id)}
              className="w-full flex items-center justify-between px-4 py-3 text-left text-white font-medium cursor-pointer"
              aria-expanded={openId === report.id}
            >
              <span>{report.teamName}</span>
              <span className="text-pub-orange">{openId === report.id ? "−" : "+"}</span>
            </button>
            {openId === report.id && (
              <div className="px-4 pb-4">
                <Markdown content={report.content} />
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}

function DraftReview({
  draft,
  busy,
  onDecision,
}: {
  draft: ReportGroup;
  busy: Busy;
  onDecision: (action: "approve" | "revise" | "reject", comment: string, target: string) => void;
}) {
  const [comment, setComment] = useState("");
  const [target, setTarget] = useState("general");
  const issues = draft.meta?.issues ?? [];
  const insights = draft.meta?.insights ?? [];

  return (
    <div className="bg-yellow-500/10 border border-yellow-400/40 rounded-lg p-6 mb-6">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
        <h3 className="text-xl font-semibold text-yellow-200">Nacrt čeka vaš pregled</h3>
        {draft.meta && (
          <span className="text-sm text-white/60">
            Alati: {draft.meta.stats.tool_calls.length} · automatske prepravke: {draft.meta.stats.retries}
          </span>
        )}
      </div>

      {issues.length > 0 && (
        <div className="bg-red-500/10 border border-red-400/40 rounded-lg p-4 mb-4" role="alert">
          <p className="font-semibold text-red-300 mb-2">
            Automatska provera nije uspela da potvrdi {issues.length} podatak(a):
          </p>
          <ul className="list-disc pl-6 text-sm text-red-200 space-y-1">
            {issues.map((issue, i) => (
              <li key={i}>{issue.message}</li>
            ))}
          </ul>
        </div>
      )}

      {insights.length > 0 && (
        <div className="flex flex-wrap gap-2 mb-4">
          {insights.map((insight, i) => (
            <span
              key={i}
              title={insight.statement}
              className="text-xs px-3 py-1 rounded-full bg-white/10 border border-white/20 text-white/80"
            >
              {INSIGHT_LABELS[insight.type] ?? insight.type}
              {insight.team ? `: ${insight.team}` : ""}
            </span>
          ))}
        </div>
      )}

      <div className="bg-black/20 rounded-lg p-4">
        <Markdown content={draft.general.content} />
      </div>
      <TeamReportList reports={draft.teams} title="Nacrti izveštaja po timovima" />

      <div className="mt-6 space-y-3">
        <label htmlFor="review-comment" className="block text-sm text-white/70">
          Komentar za agenta (obavezan ako tražite izmenu)
        </label>
        <textarea
          id="review-comment"
          value={comment}
          onChange={(e) => setComment(e.target.value)}
          rows={3}
          maxLength={1000}
          placeholder='npr. "Skrati izveštaj" ili "Naglasi pad forme tima Maxbet"'
          className="w-full bg-white/10 border border-white/30 rounded px-4 py-2 text-white placeholder-white/40"
        />
        <label htmlFor="review-target" className="block text-sm text-white/70">
          Komentar se odnosi na
        </label>
        <select
          id="review-target"
          value={target}
          onChange={(e) => setTarget(e.target.value)}
          className="bg-white/10 border border-white/30 rounded px-4 py-2 text-white"
        >
          <option value="general" className="text-black">
            Opšti izveštaj
          </option>
          <option value="all" className="text-black">
            Sve izveštaje
          </option>
          {draft.teams.map((report) => (
            <option key={report.id} value={String(report.teamId)} className="text-black">
              Izveštaj tima {report.teamName}
            </option>
          ))}
        </select>

        <div className="flex flex-wrap gap-4 pt-2">
          <Button
            label={busy === "approve" ? "Objavljivanje..." : "Odobri i objavi"}
            onClick={() => onDecision("approve", comment, target)}
            disabled={busy !== null}
          />
          <Button
            label={busy === "revise" ? "Agent prepravlja..." : "Traži izmenu"}
            onClick={() => onDecision("revise", comment, target)}
            disabled={busy !== null || comment.trim().length === 0}
          />
          <Button
            label={busy === "reject" ? "Odbijanje..." : "Odbij"}
            onClick={() => onDecision("reject", comment, target)}
            disabled={busy !== null}
            delete={true}
          />
        </div>
      </div>
    </div>
  );
}

export default function EventAnalysis({ eventId, hasResults }: { eventId: string; hasResults: boolean }) {
  const [data, setData] = useState<EventReports | null>(null);
  const [busy, setBusy] = useState<Busy>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    const res = await fetch(`/api/events/${eventId}/reports`, { credentials: "include" });
    if (res.ok) setData(await res.json());
  }, [eventId]);

  useEffect(() => {
    load();
  }, [load]);

  async function post(path: string, body: unknown, action: Exclude<Busy, null>) {
    setBusy(action);
    setError(null);
    try {
      const res = await fetch(path, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
        credentials: "include",
      });
      const payload = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(payload.error || "Greška u komunikaciji sa serverom");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Nepoznata greška");
    } finally {
      setBusy(null);
    }
  }

  if (!data) return null;
  const { published, pending, canManage } = data;
  if (!published && !canManage) return null; // igrač ne vidi ništa dok analiza nije objavljena

  const ownReports = canManage ? [] : (published?.teams ?? []);

  return (
    <div className="mb-12">
      <div className="flex flex-wrap items-center justify-between gap-4 mb-6">
        <h2 className="text-3xl font-bold text-white">AI analiza kola</h2>
        {canManage && !pending && hasResults && (
          <Button
            label={busy === "generate" ? "Agent radi..." : published ? "Generiši ponovo" : "Generiši analizu"}
            onClick={() => post(`/api/events/${eventId}/analysis`, {}, "generate")}
            disabled={busy !== null}
          />
        )}
      </div>

      {busy === "generate" && (
        <p className="text-white/70 mb-4" role="status">
          Agent povlači podatke, računa metrike i piše izveštaje. Ovo može potrajati do dva minuta.
        </p>
      )}
      {error && (
        <div className="bg-red-500/10 border border-red-400/40 rounded-lg p-4 mb-4 text-red-200" role="alert">
          {error}
        </div>
      )}

      {canManage && pending && (
        <DraftReview
          draft={pending}
          busy={busy}
          onDecision={(action, comment, target) =>
            post(`/api/events/${eventId}/analysis/review`, { action, comment, target }, action)
          }
        />
      )}

      {published ? (
        <div className="bg-white/10 border border-white/20 rounded-lg p-6">
          <Markdown content={published.general.content} />
          {ownReports.map((report) => (
            <div key={report.id} className="mt-6 pt-6 border-t border-white/20">
              <h4 className="text-lg font-semibold text-pub-orange mb-3">Izveštaj za vaš tim</h4>
              <Markdown content={report.content} />
            </div>
          ))}
          {canManage && <TeamReportList reports={published.teams} title="Objavljeni izveštaji po timovima" />}
        </div>
      ) : (
        !pending && (
          <div className="bg-white/10 border border-white/20 rounded-lg p-8 text-center">
            <p className="text-white/60 text-lg">
              {hasResults
                ? "Analiza ovog kola još nije generisana."
                : "Analiza je moguća tek kada se unesu rezultati kola."}
            </p>
          </div>
        )
      )}
    </div>
  );
}
