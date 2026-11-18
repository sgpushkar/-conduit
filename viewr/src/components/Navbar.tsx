import { useState } from "react";
import { Shield, Github, LogOut, Lock } from "lucide-react";
import { Me, logout } from "../lib/api";

interface NavbarProps {
  user: Me | null | undefined;
  onOpenAuth: () => void;
  onUserUpdate: () => void;
}

export default function Navbar({ user, onOpenAuth, onUserUpdate }: NavbarProps) {
  const [busy, setBusy] = useState(false);

  const handleLogout = async () => {
    setBusy(true);
    try {
      await logout();
      onUserUpdate();
    } finally {
      setBusy(false);
    }
  };

  return (
    <nav className="navbar" id="top-nav">
      <div className="nav-brand">
        <div className="brand-icon">
          <Shield size={16} />
        </div>
        <div className="brand-title">CONDUIT</div>
        <span className="brand-badge">v2.4</span>
      </div>

      <div className="nav-center">
        <div className="status-pill" title="Gemini 3.5 Flash & Semgrep SAST configured">
          <span className="status-dot"></span>
          <span>Pipeline Ready</span>
        </div>
      </div>

