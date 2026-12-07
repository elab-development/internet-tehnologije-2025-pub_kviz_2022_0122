import { SERVICE_KEY_HEADER } from "@/lib/serviceAuth";

/** Odgovor agentskog servisa. */
export type AgentRun = {
  thread_id: string;
  event_id: number;
  status: "PENDING_REVIEW" | "APPROVED" | "REJECTED" | "FAILED";
  general_report: string;
  team_reports: { team_id: number; team: string; content: string }[];
  insights: { team: string; type: string; statement: string; evidence: string[] }[];
  issues: { report: string; kind: string; number: string | null; message: string }[];
  metrics: Record<string, unknown>;
  stats: {
    retries: number;
    review_round: number;
    tool_calls: string[];
    insights_source: string | null;
    issue_log: number[];
    timings: { node: string; seconds: number }[];
  };
};

export type ReviewDecision = {
  action: "approve" | "revise" | "reject";
  comment?: string;
  target?: string;
};

export class AgentError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
  }
}

const TIMEOUT_MS = 240_000;

async function call(path: string, body: unknown): Promise<AgentRun> {
  const baseUrl = process.env.AGENT_SERVICE_URL ?? "http://127.0.0.1:8000";
  let response: Response;
  try {
    response = await fetch(`${baseUrl}${path}`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        [SERVICE_KEY_HEADER]: process.env.AGENT_SERVICE_KEY ?? "",
      },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
  } catch {
    throw new AgentError("AI servis nije dostupan. Proverite da li je agent-service pokrenut.", 502);
  }
  if (!response.ok) {
    const detail = await response
      .json()
      .then((data) => data?.detail)
      .catch(() => null);
    throw new AgentError(
      typeof detail === "string" ? detail : "AI servis je vratio grešku.",
      response.status === 422 || response.status === 409 || response.status === 404 ? response.status : 502,
    );
  }
  return response.json();
}

/** Pokreće analizu kola; vraća se kad graf stane na ljudskom pregledu. */
export function startAnalysis(eventId: number): Promise<AgentRun> {
  return call("/runs", { event_id: eventId });
}

/** Nastavlja pauziran graf odlukom organizatora. */
export function resumeAnalysis(threadId: string, decision: ReviewDecision): Promise<AgentRun> {
  return call(`/runs/${encodeURIComponent(threadId)}/resume`, {
    action: decision.action,
    comment: decision.comment ?? "",
    target: decision.target ?? "general",
  });
}
