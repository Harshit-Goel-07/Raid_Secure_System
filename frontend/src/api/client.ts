export type Role = "admin" | "operator" | "viewer";

export interface Session {
  token: string;
  username: string;
  role: Role;
}

export interface VaultFile {
  file_id: string;
  filename: string;
  size: number;
  created_at: string;
  owner: string;
  recovery_status: string;
  encrypted: boolean;
}

export interface VaultStatus {
  total_files: number;
  total_bytes?: number;
  healthy_nodes?: number;
  total_nodes?: number;
  [key: string]: unknown;
}

class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(
  path: string,
  token: string | null,
  init: RequestInit = {}
): Promise<T> {
  const headers: Record<string, string> = {
    ...(init.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  const res = await fetch(path, { ...init, headers });
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const body = await res.json();
      msg = body.detail || JSON.stringify(body);
    } catch {
      // ignore non-json error
    }
    throw new ApiError(res.status, msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  login: (username: string, password: string) =>
    request<{ access_token: string; username: string; role: Role }>("/auth/login", null, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    }),

  logout: (token: string) =>
    request<{ status: string }>("/auth/logout", token, { method: "POST" }),

  health: () => request<{ status: string }>("/health", null),

  vaultStatus: (token: string) => request<VaultStatus>("/vault/status", token),

  listFiles: (token: string) =>
    request<{ files: VaultFile[]; count: number }>("/files", token),

  uploadFile: (token: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<{ file_id: string; filename: string; owner: string }>("/files/upload", token, {
      method: "POST",
      body: form,
    });
  },

  downloadFile: async (token: string, fileId: string, filename: string) => {
    const res = await fetch(`/files/${encodeURIComponent(fileId)}/download`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!res.ok) {
      throw new ApiError(res.status, `Download failed (${res.status})`);
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  },

  deleteFile: (token: string, fileId: string) =>
    request<{ status: string }>(`/files/${encodeURIComponent(fileId)}`, token, {
      method: "DELETE",
    }),

  verifyAuditChain: (token: string) =>
    request<Record<string, unknown>>("/vault/audit/verify", token),

  auditLogs: (token: string, limit = 50) =>
    request<{ events: Record<string, unknown>[] }>(`/vault/audit/logs?limit=${limit}`, token),

  osAudit: (token: string) =>
    request<Record<string, unknown>>("/vault/os-audit", token),

  listNodes: (token: string) =>
    request<{ nodes: { node_id: string; healthy: boolean; chunk_count: number; bytes_used: number }[] }>(
      "/vault/nodes",
      token
    ),

  verifyVault: (token: string) =>
    request<Record<string, unknown>>("/vault/verify", token, { method: "POST" }),

  repairVault: (token: string, dryRun = false) =>
    request<Record<string, unknown>>(`/vault/repair?dry_run=${dryRun}`, token, { method: "POST" }),

  listJobs: (token: string) =>
    request<{ jobs: Record<string, unknown>[] }>("/vault/jobs", token),

  createBackup: (token: string) =>
    request<Record<string, unknown>>("/vault/backup", token, { method: "POST" }),

  listUsers: (token: string) =>
    request<{ users: { username: string; role: Role; disabled: boolean; created_at: string }[] }>(
      "/auth/users",
      token
    ),

  createUser: (token: string, username: string, password: string, role: Role) =>
    request<{ username: string; role: Role; status: string }>("/auth/register", token, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password, role }),
    }),

  toggleUserDisabled: (token: string, username: string, disabled: boolean) =>
    request<{ username: string; disabled: boolean }>(
      `/auth/users/${encodeURIComponent(username)}/disabled?disabled=${disabled}`,
      token,
      { method: "POST" }
    ),
};
