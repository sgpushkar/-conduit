import { useState, useEffect } from "react";
import {
  X,
  Search,
  FolderGit2,
  Github,
  HardDrive,
  ShieldAlert,
  Loader2,
  Lock,
  Globe,
  GitBranch,
  ArrowRight,
  ExternalLink,
} from "lucide-react";
import { Repo, repos, Me } from "../lib/api";

interface RepoExplorerModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSelectRepo: (repo: Repo) => void;
  user: Me | null | undefined;
  onOpenAuth?: () => void;
}

const LANGUAGE_COLORS: Record<string, string> = {
  JavaScript: "#f7df1e",
  TypeScript: "#3178c6",
  Python: "#3572A5",
  Go: "#00ADD8",
  Local: "#10b981",
};

export default function RepoExplorerModal({
  isOpen,
  onClose,
  onSelectRepo,
  user,
  onOpenAuth,
}: RepoExplorerModalProps) {
  const [query, setQuery] = useState("");
  const [tab, setTab] = useState<"all" | "github" | "workspace" | "benchmark">("all");
  const [repoList, setRepoList] = useState<Repo[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const loadRepos = async (q: string) => {
    setLoading(true);
    setError("");
    try {
      const data = await repos(q);
      setRepoList(data || []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to fetch repositories");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (isOpen) {
      loadRepos(query);
    }
  }, [isOpen]);

  useEffect(() => {
    if (!isOpen) return;
    const t = setTimeout(() => {
      loadRepos(query);
    }, 250);
    return () => clearTimeout(t);
  }, [query]);

  if (!isOpen) return null;

  const filtered = repoList.filter((r) => {
    if (tab === "all") return true;
    return r.source === tab;
  });

  const counts = {
    all: repoList.length,
    github: repoList.filter((r) => r.source === "github").length,
    workspace: repoList.filter((r) => r.source === "workspace").length,
    benchmark: repoList.filter((r) => r.source === "benchmark").length,
  };

