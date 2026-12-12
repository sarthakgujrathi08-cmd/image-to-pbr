import type { MaterialJob } from "../types";

const configuredBase = (import.meta.env.VITE_API_URL ?? "").trim();

/**
 * API origin. In dev we default to "" so requests go through Vite's proxy.
 * A production build without VITE_API_URL talks to localhost:8000 directly
 * (the default backend location).
 */
export const API_BASE = (
  configuredBase || (import.meta.env.DEV ? "" : "http://localhost:8000")
).replace(/\/+$/, "");

export type ApiErrorCode =
  | "network"
  | "busy"
  | "too_large"
  | "server"
  | "timeout"
  | "aborted"
  | "http";

export class ApiError extends Error {
  code: ApiErrorCode;
  status?: number;

  constructor(message: string, code: ApiErrorCode, status?: number) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.status = status;
  }
}

export function apiUrl(path: string): string {
  if (/^https?:\/\//i.test(path)) return path;
  return `${API_BASE}${path.startsWith("/") ? "" : "/"}${path}`;
}

/** Resolve map/preview URLs returned by the API (absolute or root-relative). */
export function resolveAssetUrl(url: string): string {
  return apiUrl(url);
}

export function materialUrl(id: string): string {
  return apiUrl(`/v1/materials/${encodeURIComponent(id)}`);
}

export function mapUrl(id: string, map: string): string {
  return apiUrl(`/v1/materials/${encodeURIComponent(id)}/${map}.png`);
}

export function zipUrl(id: string): string {
  return apiUrl(`/v1/materials/${encodeURIComponent(id)}/download.zip`);
}

function describeStatus(status: number, detail?: string): ApiError {
  const suffix = detail ? ` ${detail}` : "";
  if (status === 413) {
    return new ApiError(
      `The server rejected this image as too large (413).${suffix}`,
      "too_large",
      status,
    );
  }
  if (status === 429) {
    return new ApiError(
      `The generator is busy right now (429). Wait a moment and retry.${suffix}`,
      "busy",
      status,
    );
  }
  if (status >= 500) {
    return new ApiError(
      `Server error (${status}). Is the PBR backend running?${suffix}`,
      "server",
      status,
    );
  }
  return new ApiError(`Request failed (${status}).${suffix}`, "http", status);
}

async function readDetail(res: Response): Promise<string | undefined> {
  try {
    const data: unknown = await res.json();
    if (data && typeof data === "object" && "detail" in data) {
      const detail = (data as { detail?: unknown }).detail;
      if (typeof detail === "string") return detail;
      if (detail !== undefined) return JSON.stringify(detail);
    }
  } catch {
    // Not JSON – ignore.
  }
  return undefined;
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(apiUrl(path), init);
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new ApiError("Request cancelled.", "aborted");
    }
    throw new ApiError(
      "Can't reach the PBR service. Check that the backend is running and reachable.",
      "network",
    );
  }
  if (!res.ok) throw describeStatus(res.status, await readDetail(res));
  return (await res.json()) as T;
}

export interface Health {
  status: string;
  model_version: string;
}

export async function getHealth(signal?: AbortSignal): Promise<Health> {
  return requestJson<Health>("/healthz", { signal });
}

export interface CreateOptions {
  size?: number;
  directx?: boolean;
  signal?: AbortSignal;
}

export async function createMaterial(
  file: File,
  opts: CreateOptions = {},
): Promise<MaterialJob> {
  const form = new FormData();
  form.append("file", file);
  if (opts.size) form.append("size", String(opts.size));
  form.append("directx", String(opts.directx ?? false));
  return requestJson<MaterialJob>("/v1/materials", {
    method: "POST",
    body: form,
    signal: opts.signal,
  });
}

export async function getMaterial(
  id: string,
  signal?: AbortSignal,
): Promise<MaterialJob> {
  return requestJson<MaterialJob>(
    `/v1/materials/${encodeURIComponent(id)}`,
    { signal },
  );
}

export interface PollOptions {
  signal?: AbortSignal;
  intervalMs?: number;
  timeoutMs?: number;
  onUpdate?: (job: MaterialJob) => void;
}

/** Poll a material job every second until it is done/errored or times out. */
export async function pollMaterial(
  id: string,
  opts: PollOptions = {},
): Promise<MaterialJob> {
  const {
    signal,
    intervalMs = 1000,
    timeoutMs = 120_000,
    onUpdate,
  } = opts;
  const deadline = Date.now() + timeoutMs;

  for (;;) {
    if (signal?.aborted) throw new ApiError("Polling cancelled.", "aborted");
    const job = await getMaterial(id, signal);
    onUpdate?.(job);
    if (job.status === "done" || job.status === "error") return job;
    if (Date.now() > deadline) {
      throw new ApiError(
        "Timed out after 120 seconds waiting for the generator.",
        "timeout",
      );
    }
    await sleep(intervalMs, signal);
  }
}

function sleep(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new ApiError("Polling cancelled.", "aborted"));
      return;
    }
    const onAbort = () => {
      clearTimeout(timer);
      reject(new ApiError("Polling cancelled.", "aborted"));
    };
    const timer = setTimeout(() => {
      signal?.removeEventListener("abort", onAbort);
      resolve();
    }, ms);
    signal?.addEventListener("abort", onAbort, { once: true });
  });
}
