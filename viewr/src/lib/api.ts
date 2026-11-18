export const API = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

export type State =
  | "queued"
  | "cloning"
  | "awaiting_approval"
  | "cancelled"
  | "scanning"
  | "patching"
  | "reviewing"
  | "testing"
  | "completed"
  | "failed"
  | "rejected";

export interface Finding {
  id: string;
  rule: string;
  severity: "critical" | "high" | "medium" | "low" | string;
  file: string;
  line: number;
  message: string;
}

export interface Check {
  name: string;
  command: string;
  status: "passed" | "failed" | "skipped" | "unavailable";
  exit_code: number | null;
  output: string;
}

export interface Run {
  id: string;
  repo_url: string;
  base_sha: string;
  attempts: number;
  files: string[];
  local_path?: string | null;
  branch?: string | null;
  commit_sha?: string | null;
  demo: boolean;
  policy: { auto_pr: boolean; actions: string[] };
  state: State;
  verified: boolean;
  error: string;
  pr_url: string | null;
  history: { state: State; at: string; note: string }[];
  scan: { status: string; note: string; findings: Finding[] } | null;
  patch: { status: string; diff: string; explanation: string; note: string } | null;
  review: { status: string; verdict: string | null; approved: boolean | null; issues: string[]; summary: string } | null;
  tests: { checks: Check[] } | null;
}

export const TERMINAL: State[] = ["completed", "failed", "rejected", "cancelled"];

async function j<T>(r: Response): Promise<T> {
  if (!r.ok) {
    const b = await r.json().catch(() => ({}));
    const d = b.detail;
    throw new Error(
      typeof d === "string" ? d : Array.isArray(d) ? d.map((x: { msg: string }) => x.msg).join("; ") : `Request failed (${r.status})`
    );
  }
  return r.json();
}

export interface Me {
  login: string;
  user_id?: string;
  avatar_url?: string;
  demo: boolean;
  has_token?: boolean;
  csrf: string;
}

export interface Repo {
  full_name: string;
  html_url: string;
  description: string | null;
