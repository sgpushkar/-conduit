import { Bug, Code2, ShieldAlert, Terminal, CheckCircle2, Loader2, Clock } from "lucide-react";
import { Run, State, TERMINAL } from "../lib/api";

interface PipelineBoardProps {
  run: Run;
}

interface AgentCardConfig {
  id: string;
  step: string;
  stateKey: State;
  title: string;
  role: string;
  icon: typeof Bug;
  desc: string;
}

const AGENTS: AgentCardConfig[] = [
  {
    id: "scanner",
    step: "01",
    stateKey: "scanning",
    title: "Scanner",
    role: "Semgrep SAST",
    icon: Bug,
    desc: "Clones repository into isolated workspace and flags AST vulnerabilities.",
  },
  {
    id: "coder",
    step: "02",
    stateKey: "patching",
    title: "Coder",
    role: "Gemini 3.5 Flash",
    icon: Code2,
    desc: "Synthesizes minimal surgical unified diff targeting findings and verifies git apply.",
  },
  {
    id: "reviewer",
    step: "03",
    stateKey: "reviewing",
    title: "Reviewer",
    role: "Adversarial Audit",
    icon: ShieldAlert,
    desc: "Evaluates findings and diff with independent LLM pass to prevent regressions.",
  },
  {
    id: "tester",
    step: "04",
    stateKey: "testing",
    title: "Tester",
    role: "Container Sandbox",
    icon: Terminal,
    desc: "Applies patch and runs test suite in network-isolated container.",
  },
];

export default function PipelineBoard({ run }: PipelineBoardProps) {
  const getStatus = (stateKey: State) => {
    const isCurrent = run.state === stateKey;
    const isCompleted = run.history.some((h) => h.state === stateKey);
    const isFailed = run.state === "failed" || run.state === "rejected";

    if (isCurrent) return "running";
    if (isCompleted) return "done";
    if (isFailed && TERMINAL.includes(run.state)) return "waiting";
    return "waiting";
  };

  const formatRepoName = (url: string) => {
    return url.replace(/^https?:\/\/github\.com\//, "");
  };

