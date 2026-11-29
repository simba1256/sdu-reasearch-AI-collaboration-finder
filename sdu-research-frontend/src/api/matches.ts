
    
  
import { api, ApiError, type Researcher } from "./client";

export type MatchOptions = {
  text: string;
  mode: "similar" | "complementary";
  scope: "local" | "external" | "all";
  session_id: string;
  min_score: number;
};

type MatchStatus =
  | { status: "pending"; jobId?: string }
  | { status: "ready"; items: Researcher[] }
  | { status: "failed"; error: string };

const submissions = new Map<string, Promise<MatchStatus>>();

export async function getMatches(
  userId: number, options: MatchOptions, signal: AbortSignal,
): Promise<Researcher[]> {
  const key = `match-job:${userId}:${JSON.stringify(options)}`;
  let jobId = sessionStorage.getItem(key);
  if (!jobId) {
    let submission = submissions.get(key);
    if (!submission) {
      submission = api<MatchStatus>("/matches/jobs", {
        method: "POST", body: JSON.stringify(options),
      }).then(result => {
        if (result.status === "pending" && result.jobId)
          sessionStorage.setItem(key, result.jobId);
        return result;
      }).finally(() => submissions.delete(key));
      submissions.set(key, submission);
    }
    const result = await submission;
    if (result.status === "ready") return result.items;
    if (result.status === "failed") throw new Error(result.error);
    jobId = result.jobId ?? null;
    if (!jobId) throw new Error("The search could not start. Please try again.");
  }

  const deadline = Date.now() + 120_000;
  let delay = 250;
  while (!signal.aborted && Date.now() < deadline) {
    let result: MatchStatus;
    try {
      result = await api<MatchStatus>(`/matches/jobs/${jobId}`, { signal });
    } catch (error) {
      if (error instanceof ApiError && error.status === 404)
        sessionStorage.removeItem(key);
      throw error;
    }
    if (result.status !== "pending") {
      sessionStorage.removeItem(key);
      if (result.status === "failed") throw new Error(result.error);
      return result.items;
    }
    await new Promise(resolve => window.setTimeout(resolve, delay));
    delay = Math.min(delay * 2, 1000);
  }
  if (!signal.aborted) sessionStorage.removeItem(key);
  throw new Error("The search did not finish. Please try again.");
}

