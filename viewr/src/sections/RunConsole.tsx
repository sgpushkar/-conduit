import { FormEvent, useEffect, useRef, useState } from "react";
import { Check, CircleDashed, Loader2, X } from "lucide-react";
import { API, approve, authConfig, branches, cancelRun, createRun, demoLogin, getRun, logout, me, Me, reject, repos, Repo, Run, State, TERMINAL } from "../lib/api";

const STEPS: [State, string, string][] = [
  ["scanning", "Scanner", "Find vulnerabilities"], ["patching", "Coder", "Generate patches"],
  ["reviewing", "Reviewer", "Inspect the fix"], ["testing", "Tester", "Run tests"],
];
const URL_RE = /^https:\/\/github\.com\/[\w.-]+\/[\w.-]+?(\.git)?\/?$/;

function Step({ run, s }: { run: Run; s: (typeof STEPS)[number] }) {
  const reached = run.history.some((h) => h.state === s[0]);
  const active = run.state === s[0];
  const status = active ? "running" : reached ? "done" : TERMINAL.includes(run.state) ? "not reached" : "waiting";
  const Icon = active ? Loader2 : reached ? Check : status === "not reached" ? X : CircleDashed;
  return (
    <li className={`step ${status.replace(" ", "-")}`}><Icon size={18} className={active ? "spin" : ""} />
      <div><b>{s[1]} Agent</b><small>{s[2]}</small></div><em>{status}</em></li>
  );
}

function Diff({ text }: { text: string }) {
  return <pre className="diff">{text.split("\n").map((l, i) =>
    <span key={i} className={l.startsWith("+") && !l.startsWith("+++") ? "add" : l.startsWith("-") && !l.startsWith("---") ? "del" : ""}>{l + "\n"}</span>)}</pre>;
}

const msg = (x: unknown) => (x instanceof Error && x.message !== "Failed to fetch" ? x.message : `Can't reach the backend at ${API}. Start orchestr first.`);

function Account({ user, onOut }: { user: Me; onOut: () => void }) {
  return <p className="muted">Signed in as {user.login}. {user.demo && "Demo mode: local fixture repo, no GitHub operations. "}
    <button className="ghost" onClick={async () => { await logout(); onOut(); }}>Sign out</button></p>;
}

function Approval({ run, onDone }: { run: Run; onDone: (r: Run) => void }) {
  const [branch, setBranch] = useState(`conduit/fix-${run.id.slice(0, 8)}`);
  const [message, setMessage] = useState("fix: security remediation by CONDUIT");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const act = async (fn: () => Promise<unknown>) => { setBusy(true); setErr(""); try { await fn(); onDone(await getRun(run.id)); } catch (x) { setErr(msg(x)); } finally { setBusy(false); } };
  const [owner, repo] = run.repo_url.split("/").slice(-2);
  return (
    <div className="approval"><h3>Approve changes</h3>
      <dl><dt>Repository</dt><dd>{owner}/{repo}</dd><dt>Base commit</dt><dd>{run.base_sha.slice(0, 10)}</dd>
        <dt>Files changed</dt><dd>{run.files.join(", ") || "none"}</dd></dl>
      <label>Branch (must start with conduit/)<input value={branch} onChange={(e) => setBranch(e.target.value)} /></label>
      <label>Commit message and PR title<input value={message} onChange={(e) => setMessage(e.target.value)} /></label>
      <p className="muted">Approving pushes only to this branch and opens a pull request. Tests re-run before the push. The default branch is never modified.</p>
      {run.demo && <p className="muted">Demo run: pull request creation is disabled. Download the patch instead.</p>}
      <div className="row">
        <button disabled={busy || run.demo} onClick={() => act(() => approve(run.id, branch, message))}>Approve &amp; Create Pull Request</button>
        <a className="cta alt" href={`${API}/api/runs/${run.id}/diff?download=true`}>Download Patch</a>
        <button className="ghost" disabled={busy} onClick={() => act(() => reject(run.id))}>Reject Changes</button></div>
      {err && <p className="error" role="alert">{err}</p>}</div>
  );
}

