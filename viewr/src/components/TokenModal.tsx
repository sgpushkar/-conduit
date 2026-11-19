import { useState } from "react";
import {
  X,
  Github,
  Key,
  ExternalLink,
  ShieldCheck,
  Loader2,
  Info,
  ChevronDown,
  ChevronUp,
  LogOut,
  CheckCircle2,
  Lock,
} from "lucide-react";
import { API, tokenLogin, logout, Me } from "../lib/api";

interface TokenModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSuccess: () => void;
  oauthConfigured: boolean;
  user?: Me | null | undefined;
}

export default function TokenModal({
  isOpen,
  onClose,
  onSuccess,
  oauthConfigured,
  user,
}: TokenModalProps) {
  const [token, setToken] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [showOAuthHelp, setShowOAuthHelp] = useState(false);

  if (!isOpen) return null;

  const handleSubmitToken = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token.trim()) return;
    setBusy(true);
    setError("");
    try {
      await tokenLogin(token.trim());
      onSuccess();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to authenticate with GitHub token");
    } finally {
      setBusy(false);
    }
  };

  const handleOAuthClick = () => {
    if (oauthConfigured) {
      window.location.href = `${API}/auth/github/login`;
    } else {
      setShowOAuthHelp(true);
    }
  };

  const handleLogout = async () => {
    setBusy(true);
    try {
      await logout();
      onSuccess();
    } finally {
      setBusy(false);
    }
  };

