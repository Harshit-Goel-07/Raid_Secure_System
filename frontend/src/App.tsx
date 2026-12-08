import React, { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  LayoutDashboard,
  FolderLock,
  HardDrive,
  ShieldCheck,
  Wrench,
  Archive,
  Lock,
  ScrollText,
  Users,
  Settings,
  Activity,
  Sun,
  Moon,
  LogOut,
  Upload,
  Download,
  Trash2,
  Search,
  AlertCircle,
} from "lucide-react";
import { api, Session, VaultFile } from "./api/client";

type NavId =
  | "overview"
  | "files"
  | "nodes"
  | "integrity"
  | "recovery"
  | "backup"
  | "security"
  | "audit"
  | "users"
  | "settings"
  | "health";

const NAV_ITEMS: { id: NavId; label: string; icon: React.ComponentType<{ className?: string }>; adminOnly?: boolean }[] = [
  { id: "overview", label: "Overview", icon: LayoutDashboard },
  { id: "files", label: "File Explorer", icon: FolderLock },
  { id: "nodes", label: "Storage Nodes", icon: HardDrive },
  { id: "integrity", label: "Integrity Monitor", icon: ShieldCheck },
  { id: "recovery", label: "Recovery Center", icon: Wrench },
  { id: "backup", label: "Backup & Restore", icon: Archive, adminOnly: true },
  { id: "security", label: "Security Center", icon: Lock, adminOnly: true },
  { id: "audit", label: "Audit Logs", icon: ScrollText, adminOnly: true },
  { id: "users", label: "Users & Access", icon: Users, adminOnly: true },
  { id: "settings", label: "Settings", icon: Settings, adminOnly: true },
  { id: "health", label: "System Health", icon: Activity },
];

export default function App() {
  const [session, setSession] = useState<Session | null>(null);
  const [dark, setDark] = useState(false);
  const [activeNav, setActiveNav] = useState<NavId>("overview");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [loginError, setLoginError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [toast, setToast] = useState<string | null>(null);

  const qc = useQueryClient();

  const toggleTheme = () => {
    setDark((d) => {
      const next = !d;
      document.documentElement.classList.toggle("dark", next);
      return next;
    });
  };

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoginError(null);
    try {
      const res = await api.login(username, password);
      setSession({ token: res.access_token, username: res.username, role: res.role });
      setPassword("");
    } catch (err: unknown) {
      setLoginError(err instanceof Error ? err.message : "Authentication failed");
    }
  };

  const handleLogout = async () => {
    if (session) {
      try {
        await api.logout(session.token);
      } catch {
        // ignore
      }
    }
    setSession(null);
    qc.clear();
  };

  const statusQuery = useQuery({
    queryKey: ["vaultStatus", session?.token],
    queryFn: () => api.vaultStatus(session!.token),
    enabled: !!session,
  });

  const filesQuery = useQuery({
    queryKey: ["files", session?.token],
    queryFn: () => api.listFiles(session!.token),
    enabled: !!session,
  });

  const healthQuery = useQuery({
    queryKey: ["health"],
    queryFn: () => api.health(),
    enabled: !!session,
  });

  const auditVerifyQuery = useQuery({
    queryKey: ["auditVerify", session?.token],
    queryFn: () => api.verifyAuditChain(session!.token),
    enabled: !!session && session.role === "admin" && (activeNav === "audit" || activeNav === "security"),
  });

  const osAuditQuery = useQuery({
    queryKey: ["osAudit", session?.token],
    queryFn: () => api.osAudit(session!.token),
    enabled: !!session && session.role === "admin" && activeNav === "security",
  });

  const nodesQuery = useQuery({
    queryKey: ["nodes", session?.token],
    queryFn: () => api.listNodes(session!.token),
    enabled: !!session && (activeNav === "nodes" || activeNav === "overview"),
  });

  const jobsQuery = useQuery({
    queryKey: ["jobs", session?.token],
    queryFn: () => api.listJobs(session!.token),
    enabled: !!session && (activeNav === "recovery" || activeNav === "backup"),
  });

  const auditLogsQuery = useQuery({
    queryKey: ["auditLogs", session?.token],
    queryFn: () => api.auditLogs(session!.token),
    enabled: !!session && session.role === "admin" && activeNav === "audit",
  });

  const usersQuery = useQuery({
    queryKey: ["users", session?.token],
    queryFn: () => api.listUsers(session!.token),
    enabled: !!session && session.role === "admin" && activeNav === "users",
  });

  const [verifyResult, setVerifyResult] = useState<Record<string, unknown> | null>(null);
  const [repairResult, setRepairResult] = useState<Record<string, unknown> | null>(null);
  const [backupResult, setBackupResult] = useState<Record<string, unknown> | null>(null);
  const [newUser, setNewUser] = useState({ username: "", password: "", role: "operator" as "admin" | "operator" | "viewer" });

  const verifyMutation = useMutation({
    mutationFn: () => api.verifyVault(session!.token),
    onSuccess: (res) => { setVerifyResult(res); setToast("Integrity scan complete"); },
    onError: (err: unknown) => setToast(err instanceof Error ? err.message : "Verify failed"),
  });

  const repairMutation = useMutation({
    mutationFn: (dryRun: boolean) => api.repairVault(session!.token, dryRun),
    onSuccess: (res) => {
      setRepairResult(res);
      setToast("Repair job finished");
      qc.invalidateQueries({ queryKey: ["jobs"] });
      qc.invalidateQueries({ queryKey: ["vaultStatus"] });
    },
    onError: (err: unknown) => setToast(err instanceof Error ? err.message : "Repair failed"),
  });

  const backupMutation = useMutation({
    mutationFn: () => api.createBackup(session!.token),
    onSuccess: (res) => {
      setBackupResult(res);
      setToast("Signed backup created");
      qc.invalidateQueries({ queryKey: ["jobs"] });
    },
    onError: (err: unknown) => setToast(err instanceof Error ? err.message : "Backup failed"),
  });

  const createUserMutation = useMutation({
    mutationFn: () => api.createUser(session!.token, newUser.username, newUser.password, newUser.role),
    onSuccess: (res) => {
      setToast(`Created user ${res.username}`);
      setNewUser({ username: "", password: "", role: "operator" });
      qc.invalidateQueries({ queryKey: ["users"] });
    },
    onError: (err: unknown) => setToast(err instanceof Error ? err.message : "User creation failed"),
  });

  const uploadMutation = useMutation({
    mutationFn: (file: File) => api.uploadFile(session!.token, file),
    onSuccess: (res) => {
      setToast(`Uploaded ${res.filename}`);
      qc.invalidateQueries({ queryKey: ["files"] });
      qc.invalidateQueries({ queryKey: ["vaultStatus"] });
    },
    onError: (err: unknown) => setToast(err instanceof Error ? err.message : "Upload failed"),
  });

  const deleteMutation = useMutation({
    mutationFn: (fileId: string) => api.deleteFile(session!.token, fileId),
    onSuccess: () => {
      setToast("File deleted");
      qc.invalidateQueries({ queryKey: ["files"] });
      qc.invalidateQueries({ queryKey: ["vaultStatus"] });
    },
    onError: (err: unknown) => setToast(err instanceof Error ? err.message : "Delete failed"),
  });

  if (!session) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-100 dark:bg-slate-950 p-4">
        <div className="w-full max-w-sm bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-6 shadow-sm">
          <div className="flex items-center gap-2 mb-4">
            <ShieldCheck className="w-5 h-5 text-slate-700 dark:text-slate-200" />
            <h1 className="text-base font-semibold tracking-tight">RAID Secure Vault</h1>
          </div>
          <p className="text-xs text-slate-500 dark:text-slate-400 mb-4">
            Sign in with your local vault credentials.
          </p>
          <form onSubmit={handleLogin} className="space-y-3">
            <div>
              <label className="block text-xs font-medium mb-1">Username</label>
              <input
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                required
                className="w-full px-3 py-1.5 text-sm rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950"
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Password</label>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                className="w-full px-3 py-1.5 text-sm rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950"
              />
            </div>
            {loginError && (
              <div className="text-xs text-red-600 dark:text-red-400 flex items-center gap-1.5">
                <AlertCircle className="w-3.5 h-3.5" />
                <span>{loginError}</span>
              </div>
            )}
            <button
              type="submit"
              className="w-full py-1.5 px-3 text-sm font-medium rounded bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900 hover:opacity-90"
            >
              Sign in
            </button>
          </form>
        </div>
      </div>
    );
  }

  const visibleNav = NAV_ITEMS.filter((item) => !item.adminOnly || session.role === "admin");
  const files: VaultFile[] = (filesQuery.data?.files ?? []).filter((f) =>
    f.filename.toLowerCase().includes(search.toLowerCase()) || f.file_id.toLowerCase().includes(search.toLowerCase())
  );

  return (
    <div className="min-h-screen flex bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100">
      <aside className="w-56 border-r border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 flex flex-col">
        <div className="h-12 px-4 flex items-center gap-2 border-b border-slate-200 dark:border-slate-800 font-semibold text-sm">
          <ShieldCheck className="w-4 h-4" />
          <span>RAID Secure Vault</span>
        </div>
        <nav className="flex-1 p-2 space-y-0.5 overflow-y-auto">
          {visibleNav.map((item) => {
            const Icon = item.icon;
            const active = activeNav === item.id;
            return (
              <button
                key={item.id}
                onClick={() => setActiveNav(item.id)}
                className={`w-full flex items-center gap-2.5 px-2.5 py-1.5 rounded text-xs font-medium text-left ${
                  active
                    ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
                    : "text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800"
                }`}
              >
                <Icon className="w-3.5 h-3.5 shrink-0" />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>
      </aside>

      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-12 px-4 border-b border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 flex items-center justify-between text-xs">
          <div className="flex items-center gap-2">
            <span className="px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800 font-mono">
              {session.username} ({session.role})
            </span>
            {toast && (
              <span className="px-2 py-0.5 rounded bg-slate-200 dark:bg-slate-700 text-slate-800 dark:text-slate-200">
                {toast}
              </span>
            )}
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={toggleTheme}
              aria-label="Toggle theme"
              className="p-1.5 rounded border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              {dark ? <Sun className="w-3.5 h-3.5" /> : <Moon className="w-3.5 h-3.5" />}
            </button>
            <button
              onClick={handleLogout}
              className="flex items-center gap-1 px-2.5 py-1 rounded border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              <LogOut className="w-3.5 h-3.5" />
              <span>Logout</span>
            </button>
          </div>
        </header>

        <main className="flex-1 p-4 overflow-y-auto space-y-4">
          {activeNav === "overview" && (
            <div className="space-y-4">
              <h2 className="text-sm font-semibold">Vault Overview</h2>
              {statusQuery.isLoading ? (
                <p className="text-xs text-slate-500">Loading vault status...</p>
              ) : statusQuery.error ? (
                <p className="text-xs text-red-600">Failed to load vault status.</p>
              ) : (
                <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                  <div className="p-3 rounded border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900">
                    <div className="text-xs text-slate-500">Stored Files</div>
                    <div className="text-lg font-semibold mt-1">{filesQuery.data?.count ?? 0}</div>
                  </div>
                  <div className="p-3 rounded border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900">
                    <div className="text-xs text-slate-500">API Health</div>
                    <div className="text-lg font-semibold mt-1">{healthQuery.data?.status ?? "unknown"}</div>
                  </div>
                  <div className="p-3 rounded border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900">
                    <div className="text-xs text-slate-500">Healthy Nodes</div>
                    <div className="text-lg font-semibold mt-1">{String(statusQuery.data?.healthy_nodes ?? "-")}</div>
                  </div>
                  <div className="p-3 rounded border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900">
                    <div className="text-xs text-slate-500">Total Nodes</div>
                    <div className="text-lg font-semibold mt-1">{String(statusQuery.data?.total_nodes ?? "-")}</div>
                  </div>
                </div>
              )}
            </div>
          )}

          {activeNav === "files" && (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-sm font-semibold">File Explorer</h2>
                <div className="flex items-center gap-2">
                  <div className="relative">
                    <Search className="w-3.5 h-3.5 absolute left-2.5 top-2 text-slate-400" />
                    <input
                      value={search}
                      onChange={(e) => setSearch(e.target.value)}
                      placeholder="Filter files..."
                      className="pl-8 pr-2.5 py-1 text-xs rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900"
                    />
                  </div>
                  {session.role !== "viewer" && (
                    <label className="flex items-center gap-1.5 px-2.5 py-1 text-xs font-medium rounded bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900 cursor-pointer">
                      <Upload className="w-3.5 h-3.5" />
                      <span>Upload</span>
                      <input
                        type="file"
                        className="hidden"
                        onChange={(e) => {
                          const f = e.target.files?.[0];
                          if (f) uploadMutation.mutate(f);
                        }}
                      />
                    </label>
                  )}
                </div>
              </div>

              <div className="border border-slate-200 dark:border-slate-800 rounded bg-white dark:bg-slate-900 overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead className="border-b border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950 text-slate-500">
                    <tr>
                      <th className="py-2 px-3 font-medium">Filename</th>
                      <th className="py-2 px-3 font-medium">File ID</th>
                      <th className="py-2 px-3 font-medium">Size</th>
                      <th className="py-2 px-3 font-medium">Owner</th>
                      <th className="py-2 px-3 font-medium">Status</th>
                      <th className="py-2 px-3 font-medium text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                    {files.length === 0 ? (
                      <tr>
                        <td colSpan={6} className="py-6 text-center text-slate-500">
                          No files found.
                        </td>
                      </tr>
                    ) : (
                      files.map((f) => (
                        <tr key={f.file_id} className="hover:bg-slate-50 dark:hover:bg-slate-800/50">
                          <td className="py-2 px-3 font-medium">{f.filename}</td>
                          <td className="py-2 px-3 font-mono text-slate-500">{f.file_id.slice(0, 12)}</td>
                          <td className="py-2 px-3">{f.size} B</td>
                          <td className="py-2 px-3">{f.owner}</td>
                          <td className="py-2 px-3">{f.recovery_status}</td>
                          <td className="py-2 px-3 text-right space-x-2">
                            <button
                              onClick={() => api.downloadFile(session.token, f.file_id, f.filename)}
                              className="inline-flex items-center gap-1 px-2 py-0.5 rounded border border-slate-300 dark:border-slate-700"
                            >
                              <Download className="w-3 h-3" />
                              <span>Download</span>
                            </button>
                            {session.role !== "viewer" && (
                              <button
                                onClick={() => deleteMutation.mutate(f.file_id)}
                                className="inline-flex items-center gap-1 px-2 py-0.5 rounded border border-red-300 text-red-600 dark:border-red-800 dark:text-red-400"
                              >
                                <Trash2 className="w-3 h-3" />
                                <span>Delete</span>
                              </button>
                            )}
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {(activeNav === "audit" || activeNav === "security") && (
            <div className="space-y-3">
              <h2 className="text-sm font-semibold">
                {activeNav === "audit" ? "Audit Chain & Recent Events" : "Security & OS Hardening"}
              </h2>
              <pre className="p-3 rounded border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 text-xs overflow-x-auto">
                {JSON.stringify(
                  activeNav === "audit" ? auditVerifyQuery.data ?? "Loading..." : osAuditQuery.data ?? "Loading...",
                  null,
                  2
                )}
              </pre>
              {activeNav === "audit" && (
                <div className="border border-slate-200 dark:border-slate-800 rounded bg-white dark:bg-slate-900 overflow-x-auto">
                  <table className="w-full text-xs text-left">
                    <thead className="border-b border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950 text-slate-500">
                      <tr>
                        <th className="py-2 px-3">Seq</th>
                        <th className="py-2 px-3">Action</th>
                        <th className="py-2 px-3">Actor</th>
                        <th className="py-2 px-3">Target</th>
                        <th className="py-2 px-3">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                      {(auditLogsQuery.data?.events ?? []).map((ev, idx) => (
                        <tr key={idx}>
                          <td className="py-1.5 px-3 font-mono">{String(ev.seq ?? idx)}</td>
                          <td className="py-1.5 px-3 font-medium">{String(ev.action ?? "")}</td>
                          <td className="py-1.5 px-3">{String(ev.actor ?? "")}</td>
                          <td className="py-1.5 px-3 font-mono">{String(ev.target ?? "")}</td>
                          <td className="py-1.5 px-3">{String(ev.status ?? "")}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}

          {activeNav === "nodes" && (
            <div className="space-y-3">
              <h2 className="text-sm font-semibold">Storage Nodes (Logical Directories)</h2>
              <div className="border border-slate-200 dark:border-slate-800 rounded bg-white dark:bg-slate-900 overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead className="border-b border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950 text-slate-500">
                    <tr>
                      <th className="py-2 px-3">Node ID</th>
                      <th className="py-2 px-3">Status</th>
                      <th className="py-2 px-3">Chunks</th>
                      <th className="py-2 px-3">Disk Used</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                    {(nodesQuery.data?.nodes ?? []).map((n) => (
                      <tr key={n.node_id}>
                        <td className="py-2 px-3 font-mono">{n.node_id}</td>
                        <td className="py-2 px-3">{n.healthy ? "Healthy" : "Missing"}</td>
                        <td className="py-2 px-3">{n.chunk_count}</td>
                        <td className="py-2 px-3">{n.bytes_used} B</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {activeNav === "integrity" && (
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold">Integrity Monitor</h2>
                {session.role !== "viewer" && (
                  <button
                    onClick={() => verifyMutation.mutate()}
                    className="px-3 py-1.5 text-xs font-medium rounded bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
                  >
                    Run Integrity Verification
                  </button>
                )}
              </div>
              <pre className="p-3 rounded border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 text-xs">
                {verifyResult ? JSON.stringify(verifyResult, null, 2) : "Click 'Run Integrity Verification' to scan all chunks and replicas."}
              </pre>
            </div>
          )}

          {activeNav === "recovery" && (
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold">Recovery Center</h2>
                {session.role === "admin" && (
                  <div className="space-x-2">
                    <button
                      onClick={() => repairMutation.mutate(true)}
                      className="px-3 py-1.5 text-xs font-medium rounded border border-slate-300 dark:border-slate-700"
                    >
                      Dry-Run Preview
                    </button>
                    <button
                      onClick={() => repairMutation.mutate(false)}
                      className="px-3 py-1.5 text-xs font-medium rounded bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
                    >
                      Repair All Degraded Files
                    </button>
                  </div>
                )}
              </div>
              {repairResult && (
                <pre className="p-3 rounded border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 text-xs">
                  {JSON.stringify(repairResult, null, 2)}
                </pre>
              )}
              <h3 className="text-xs font-semibold text-slate-500">Recent Jobs</h3>
              <pre className="p-3 rounded border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 text-xs overflow-x-auto">
                {JSON.stringify(jobsQuery.data?.jobs ?? [], null, 2)}
              </pre>
            </div>
          )}

          {activeNav === "backup" && (
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold">Backup &amp; Restore</h2>
                <button
                  onClick={() => backupMutation.mutate()}
                  className="px-3 py-1.5 text-xs font-medium rounded bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
                >
                  Create HMAC-Signed Backup
                </button>
              </div>
              <pre className="p-3 rounded border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 text-xs">
                {backupResult ? JSON.stringify(backupResult, null, 2) : "Creates an encrypted vault snapshot archive (keys excluded) with an HMAC manifest."}
              </pre>
            </div>
          )}

          {activeNav === "users" && (
            <div className="space-y-3">
              <h2 className="text-sm font-semibold">Users &amp; Access (RBAC)</h2>
              <div className="flex flex-wrap gap-2 p-3 rounded border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900">
                <input
                  value={newUser.username}
                  onChange={(e) => setNewUser({ ...newUser, username: e.target.value })}
                  placeholder="Username"
                  className="px-2.5 py-1 text-xs rounded border border-slate-300 dark:border-slate-700 bg-transparent"
                />
                <input
                  type="password"
                  value={newUser.password}
                  onChange={(e) => setNewUser({ ...newUser, password: e.target.value })}
                  placeholder="Password (min 8)"
                  className="px-2.5 py-1 text-xs rounded border border-slate-300 dark:border-slate-700 bg-transparent"
                />
                <select
                  value={newUser.role}
                  onChange={(e) => setNewUser({ ...newUser, role: e.target.value as "admin" | "operator" | "viewer" })}
                  className="px-2.5 py-1 text-xs rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900"
                >
                  <option value="operator">operator</option>
                  <option value="viewer">viewer</option>
                  <option value="admin">admin</option>
                </select>
                <button
                  onClick={() => createUserMutation.mutate()}
                  className="px-3 py-1 text-xs font-medium rounded bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
                >
                  Create User
                </button>
              </div>
              <div className="border border-slate-200 dark:border-slate-800 rounded bg-white dark:bg-slate-900 overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead className="border-b border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950 text-slate-500">
                    <tr>
                      <th className="py-2 px-3">Username</th>
                      <th className="py-2 px-3">Role</th>
                      <th className="py-2 px-3">Status</th>
                      <th className="py-2 px-3 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                    {(usersQuery.data?.users ?? []).map((u) => (
                      <tr key={u.username}>
                        <td className="py-2 px-3 font-medium">{u.username}</td>
                        <td className="py-2 px-3">{u.role}</td>
                        <td className="py-2 px-3">{u.disabled ? "Disabled" : "Active"}</td>
                        <td className="py-2 px-3 text-right">
                          {u.username !== session.username && (
                            <button
                              onClick={async () => {
                                await api.toggleUserDisabled(session.token, u.username, !u.disabled);
                                qc.invalidateQueries({ queryKey: ["users"] });
                              }}
                              className="px-2 py-0.5 rounded border border-slate-300 dark:border-slate-700"
                            >
                              {u.disabled ? "Enable" : "Disable"}
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {(activeNav === "settings" || activeNav === "health") && (
            <div className="space-y-3">
              <h2 className="text-sm font-semibold">
                {activeNav === "settings" ? "Vault Configuration Summary" : "System Health"}
              </h2>
              <pre className="p-3 rounded border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 text-xs">
                {JSON.stringify(
                  activeNav === "settings" ? statusQuery.data ?? {} : healthQuery.data ?? {},
                  null,
                  2
                )}
              </pre>
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
