import { useState } from "react";
import {
  ShieldCheck,
  ShieldAlert,
  FileCode,
  XCircle,
  Copy,
  Download,
  GitPullRequest,
  Terminal,
  ExternalLink,
  Loader2,
  RefreshCw,
  AlertTriangle,
  Lock,
  HardDrive,
  GitBranch,
  CheckCircle2,
  Folder,
  Github,
} from "lucide-react";
import { Run, approve, reject, getRun } from "../lib/api";

interface RemediationWorkspaceProps {
  run: Run;
  onRunUpdate: (updated: Run) => void;
  onReset: () => void;
  onOpenAuth?: () => void;
}

export default function RemediationWorkspace({ run, onRunUpdate, onReset, onOpenAuth }: RemediationWorkspaceProps) {
  const [activeTab, setActiveTab] = useState<"findings" | "diff" | "review" | "tests">("findings");
  const [copiedDiff, setCopiedDiff] = useState(false);
  const [copiedPath, setCopiedPath] = useState(false);
  const [branch, setBranch] = useState(run.branch || `conduit/fix-${run.id.slice(0, 8)}`);
  const [commitMsg, setCommitMsg] = useState("fix: automated security remediation by CONDUIT");
  const [patToken, setPatToken] = useState("");
  const [approving, setApproving] = useState(false);
  const [actionError, setActionError] = useState("");
  const [showPrOptions, setShowPrOptions] = useState(false);

  const isAwaitingApproval = run.state === "awaiting_approval";
  const isTerminal = ["completed", "failed", "rejected", "cancelled"].includes(run.state);

  const handleCopyDiff = () => {
    if (!run.patch?.diff) return;
    navigator.clipboard.writeText(run.patch.diff);
    setCopiedDiff(true);
    setTimeout(() => setCopiedDiff(false), 2000);
  };

  const handleCopyPath = () => {
    if (!run.local_path) return;
    navigator.clipboard.writeText(run.local_path);
    setCopiedPath(true);
    setTimeout(() => setCopiedPath(false), 2000);
  };

  const handleDownloadPatch = () => {
    if (!run.patch?.diff) return;
    const blob = new Blob([run.patch.diff], { type: "text/x-diff;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `conduit-${run.id.slice(0, 8)}.patch`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  };

  const handleAction = async (action: "pr" | "branch" | "local" | "discard") => {
    setApproving(true);
    setActionError("");
    try {
      if (action === "discard") {
        await reject(run.id);
      } else {
        await approve(run.id, action, branch, commitMsg, patToken.trim() || undefined);
      }
      const refreshed = await getRun(run.id);
      onRunUpdate(refreshed);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : `Failed to execute ${action} action`);
    } finally {
      setApproving(false);
    }
  };

  return (
    <section className="results-card" id="remediation-workspace">
      {/* VERDICT BANNER */}
      <div className={`verdict-banner ${run.verified ? "verified" : run.state === "failed" || run.state === "rejected" ? "failed" : "neutral"}`}>
        <div className="verdict-left">
          <div className="verdict-icon">
            {run.pr_url ? (
              <GitPullRequest size={18} />
            ) : run.verified ? (
              <ShieldCheck size={18} />
            ) : run.state === "rejected" ? (
              <XCircle size={18} />
            ) : (
              <ShieldAlert size={18} />
            )}
          </div>
          <div>
            <h3 className="verdict-title">
              {run.pr_url
                ? "Pull Request Successfully Created"
                : isAwaitingApproval
                  ? "Remediation Applied & Verified Locally"
                  : run.state === "rejected"
                    ? "Remediation Rejected by User"
                    : run.state === "failed"
                      ? "Pipeline Run Failed"
                      : run.state === "completed"
                        ? "Pipeline Run Completed"
                        : "Remediation in Progress"}
            </h3>
            <p className="verdict-subtitle">
              {run.pr_url ? (
                <a href={run.pr_url} target="_blank" rel="noreferrer" style={{ color: "var(--accent)", display: "inline-flex", alignItems: "center", gap: 4 }}>
                  {run.pr_url} <ExternalLink size={11} />
                </a>
              ) : isAwaitingApproval ? (
                "Fixes applied to local repository workspace. Review changes below and choose your push action."
              ) : run.error ? (
                run.error
              ) : (
                run.history[run.history.length - 1]?.note || "Executing active pipeline stage."
              )}
            </p>
          </div>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          {run.patch?.diff && (
            <button
              className="btn-secondary"
              onClick={handleDownloadPatch}
              id="btn-download-patch"
              type="button"
            >
              <Download size={13} />
              <span>Download .patch</span>
            </button>
          )}

          {isTerminal && (
            <button className="btn-secondary" onClick={onReset} id="btn-start-another">
              <RefreshCw size={12} />
              <span>New Scan</span>
            </button>
          )}
        </div>
      </div>

      {actionError && (
        <div className="alert-error" role="alert">
          <AlertTriangle size={15} />
          <span>{actionError}</span>
        </div>
      )}

      {/* "READY TO PUSH?" INTERACTIVE DECISION CARD */}
