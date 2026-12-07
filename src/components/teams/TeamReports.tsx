"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import type { TeamReportItem } from "@/constants/types";
import Markdown from "../Markdown";

/** Objavljeni AI izveštaji tima (vidljivi samo članovima tima). */
export default function TeamReports({ teamId }: { teamId: number }) {
  const [reports, setReports] = useState<TeamReportItem[] | null>(null);
  const [openId, setOpenId] = useState<number | null>(null);

  useEffect(() => {
    let cancelled = false;
    fetch(`/api/team/${teamId}/reports`, { credentials: "include" })
      .then((res) => (res.ok ? res.json() : null))
      .then((data: TeamReportItem[] | null) => {
        if (cancelled || !data) return;
        setReports(data);
        setOpenId(data[0]?.id ?? null); // najnoviji izveštaj je otvoren
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [teamId]);

  if (!reports) return null;

  return (
    <div className="bg-white/10 border border-white/20 rounded-lg p-6">
      <h2 className="text-2xl font-bold text-white mb-4">AI izveštaji tima</h2>
      {reports.length === 0 ? (
        <p className="text-white/60">Još nema objavljenih izveštaja za ovaj tim.</p>
      ) : (
        <div className="space-y-2">
          {reports.map((report) => (
            <div key={report.id} className="bg-white/5 border border-white/15 rounded-lg">
              <button
                type="button"
                onClick={() => setOpenId(openId === report.id ? null : report.id)}
                className="w-full flex items-center justify-between gap-4 px-4 py-3 text-left cursor-pointer"
                aria-expanded={openId === report.id}
              >
                <span className="text-white font-medium">{report.eventName}</span>
                <span className="text-white/60 text-sm whitespace-nowrap">
                  {new Date(report.eventDate).toLocaleDateString("sr-Latn-RS")}
                </span>
              </button>
              {openId === report.id && (
                <div className="px-4 pb-4 space-y-3">
                  <Markdown content={report.content} />
                  <Link href={`/events/${report.eventId}`} className="inline-block text-pub-orange hover:underline">
                    Pogledaj celo kolo →
                  </Link>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
