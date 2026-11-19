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

  return (
    <div className="modal-overlay" onClick={onClose} id="modal-auth-overlay">
      <div
        className="modal-card"
        onClick={(e) => e.stopPropagation()}
        id="modal-auth-card"
        style={{ maxWidth: 480 }}
      >
        {/* Header */}
        <div className="modal-header">
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <div
              style={{
                width: 34,
                height: 34,
                borderRadius: 8,
                background: "rgba(255, 255, 255, 0.06)",
                border: "1px solid var(--border-subtle)",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                color: "#fff",
              }}
            >
              <Github size={18} />
            </div>
            <div>
              <h3 className="modal-title" style={{ fontSize: "16px", fontWeight: 700 }}>
                GitHub Authentication
              </h3>
              <p style={{ fontSize: "12px", color: "var(--fg-muted)" }}>
                Sign in to scan private repositories and create remediation PRs
              </p>
            </div>
          </div>
          <button className="modal-close" onClick={onClose} id="btn-close-modal">
            <X size={16} />
          </button>
        </div>

        {error && (
          <div className="alert-error" role="alert" style={{ fontSize: "12px" }}>
            <span>{error}</span>
          </div>
        )}

        {/* If user is already authenticated */}
        {user?.has_token ? (
          <div
            style={{
              background: "rgba(16, 185, 129, 0.08)",
              border: "1px solid var(--emerald-border)",
              borderRadius: 12,
              padding: 16,
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: 12,
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
              {user.avatar_url ? (
                <img
                  src={user.avatar_url}
                  alt={user.login}
                  style={{ width: 36, height: 36, borderRadius: "50%", objectFit: "cover" }}
                />
              ) : (
                <div
                  style={{
                    width: 36,
                    height: 36,
                    borderRadius: "50%",
                    background: "var(--emerald-soft)",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    color: "var(--emerald)",
                  }}
                >
                  <CheckCircle2 size={18} />
                </div>
              )}
              <div>
                <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                  <span style={{ fontSize: "14px", fontWeight: 600, color: "var(--fg-main)" }}>
                    {user.login}
                  </span>
                  <span
                    style={{
                      fontSize: "10px",
                      fontWeight: 600,
                      color: "var(--emerald)",
                      background: "var(--emerald-soft)",
                      padding: "1px 6px",
                      borderRadius: 4,
                    }}
                  >
                    Connected
                  </span>
                </div>
                <p style={{ fontSize: "12px", color: "var(--fg-muted)", marginTop: 2 }}>
                  Authenticated with full repository access
                </p>
              </div>
            </div>
            <button
              type="button"
              className="btn-danger"
              onClick={handleLogout}
              disabled={busy}
              style={{ fontSize: "12px", padding: "6px 12px", gap: 5 }}
            >
              <LogOut size={12} />
              <span>Sign Out</span>
            </button>
          </div>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
            {/* Primary OAuth Action: Continue with GitHub */}
            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              <button
                type="button"
                id="btn-oauth-continue"
                onClick={handleOAuthClick}
                style={{
                  width: "100%",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  gap: 10,
                  padding: "12px 18px",
                  borderRadius: 10,
                  background: "#24292f",
                  color: "#ffffff",
                  border: "1px solid rgba(255, 255, 255, 0.15)",
                  fontSize: "14px",
