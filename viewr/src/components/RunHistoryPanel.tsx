import { Clock, ShieldCheck, ShieldAlert, XCircle, GitPullRequest } from "lucide-react";
import { Run } from "../lib/api";

interface RunHistoryPanelProps {
  runs: Run[];
  activeRunId?: string;
  onSelectRun: (run: Run) => void;
}

export default function RunHistoryPanel({ runs, activeRunId, onSelectRun }: RunHistoryPanelProps) {
  if (runs.length === 0) return null;

  const shortRepo = (url: string) => url.replace(/^https?:\/\/github\.com\//, "");

  return (
    <section
      aria-label="Recent Runs"
      style={{
        maxWidth: 980,
        margin: "0 auto",
        width: "100%",
        background: "rgba(255, 255, 255, 0.02)",
        border: "1px solid var(--border-subtle)",
        borderRadius: 14,
        padding: "12px 16px",
        display: "flex",
        flexDirection: "column",
        gap: 10,
      }}
    >
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", fontSize: "12px", color: "var(--fg-dim)" }}>
        <span style={{ display: "inline-flex", alignItems: "center", gap: 6, fontWeight: 600, color: "var(--fg-muted)" }}>
          <Clock size={13} />
          Recent Remediation Runs ({runs.length})
        </span>
        <span>Click a run to inspect findings, diffs, or PR status</span>
      </div>

      <div style={{ display: "flex", gap: 8, overflowX: "auto", paddingBottom: 2 }}>
        {runs.map((r) => {
          const isActive = r.id === activeRunId;
          return (
            <button
              key={r.id}
              type="button"
              onClick={() => onSelectRun(r)}
              style={{
                flexShrink: 0,
                display: "flex",
                alignItems: "center",
                gap: 8,
                padding: "7px 12px",
                borderRadius: 10,
                border: `1px solid ${isActive ? "var(--accent)" : "var(--border-subtle)"}`,
                background: isActive ? "rgba(255,255,255,0.06)" : "rgba(255,255,255,0.02)",
                color: "var(--fg-main)",
                fontSize: "12px",
                cursor: "pointer",
              }}
            >
              {r.pr_url ? (
                <GitPullRequest size={13} color="var(--emerald)" />
              ) : r.verified ? (
                <ShieldCheck size={13} color="var(--emerald)" />
              ) : r.state === "failed" || r.state === "rejected" ? (
                <XCircle size={13} color="var(--crimson)" />
              ) : (
                <ShieldAlert size={13} color="var(--amber)" />
              )}
              <span style={{ fontWeight: 600 }}>{shortRepo(r.repo_url)}</span>
              <span style={{ fontFamily: "var(--font-mono)", fontSize: "10px", color: "var(--fg-dim)" }}>
                {r.state}
              </span>
            </button>
          );
        })}
      </div>
    </section>
  );
}
