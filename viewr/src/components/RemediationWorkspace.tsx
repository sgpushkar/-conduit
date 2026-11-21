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

