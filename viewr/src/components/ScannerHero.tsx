import { useState, useEffect } from "react";
import {
  GitBranch,
  Play,
  Sparkles,
  Loader2,
  GitPullRequest,
  Search,
  Shield,
  ChevronDown,
  ChevronUp,
  Lock,
  FolderGit2,
  Github,
  HardDrive,
  Globe,
} from "lucide-react";
import { branchesByUrl, Me, Repo } from "../lib/api";
import RepoExplorerModal from "./RepoExplorerModal";

interface ScannerHeroProps {
  user: Me | null | undefined;
  onLaunch: (repoUrl: string, branch: string, autoPr: boolean, patToken?: string) => Promise<void>;
  busy: boolean;
  onOpenAuth: () => void;
}

const PRESETS = [
  { label: "Node/Express Testbed", url: "https://github.com/sgpushkar/Vulnerability-repo_test", branch: "main" },
  { label: "OWASP NodeGoat", url: "https://github.com/OWASP/NodeGoat", branch: "master" },
  { label: "Pallets Flask", url: "https://github.com/pallets/flask", branch: "main" },
  { label: "Gin Framework", url: "https://github.com/gin-gonic/gin", branch: "master" },
];

export default function ScannerHero({ user, onLaunch, busy, onOpenAuth }: ScannerHeroProps) {
  const [repoUrl, setRepoUrl] = useState("https://github.com/sgpushkar/Vulnerability-repo_test");
  const [branch, setBranch] = useState("main");
  const [branchesList, setBranchesList] = useState<string[]>(["main"]);
  const [autoPr, setAutoPr] = useState(false);
  const [fetchingBranches, setFetchingBranches] = useState(false);
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [customPat, setCustomPat] = useState("");
  const [isExplorerOpen, setIsExplorerOpen] = useState(false);
  const [selectedRepo, setSelectedRepo] = useState<Repo | null>(null);

  // Auto-fetch branches when repoUrl changes
  useEffect(() => {
    if (!repoUrl || !repoUrl.startsWith("http")) return;
    const t = setTimeout(async () => {
      setFetchingBranches(true);
      try {
        const b = await branchesByUrl(repoUrl.trim());
        if (b && b.length > 0) {
          setBranchesList(b);
          if (!b.includes(branch)) {
            setBranch(b[0]);
          }
        }
      } catch {
        setBranchesList(["main", "master"]);
      } finally {
        setFetchingBranches(false);
      }
    }, 600);
    return () => clearTimeout(t);
  }, [repoUrl]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!repoUrl.trim() || busy) return;
    const canAutoPr = autoPr && Boolean(user?.has_token || customPat.trim());
    onLaunch(repoUrl.trim(), branch, canAutoPr, customPat.trim() || undefined);
  };

  const selectPreset = (p: typeof PRESETS[number]) => {
    setRepoUrl(p.url);
    setBranch(p.branch);
    setSelectedRepo(null);
  };

  const handleSelectRepo = (r: Repo) => {
    setSelectedRepo(r);
    setRepoUrl(r.html_url);
    if (r.default_branch) {
      setBranch(r.default_branch);
    }
  };

