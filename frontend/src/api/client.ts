import type { BrandSnapshot, JobCreated, JobStatus, KeywordApprovalRequest, PipelineRequest } from "./types";

// Strip a trailing slash so a VITE_API_BASE_URL ending in "/" doesn't double up into "//api/...".
const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000").replace(/\/+$/, "");

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    const body = await res.text().catch(() => "");
    throw new ApiError(res.status, body || res.statusText);
  }
  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}

export function startPipeline(payload: PipelineRequest): Promise<JobCreated> {
  return request("/api/pipeline", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getJobStatus(jobId: string): Promise<JobStatus> {
  return request(`/api/jobs/${encodeURIComponent(jobId)}`);
}

export function approveKeywords(jobId: string, payload: KeywordApprovalRequest): Promise<JobStatus> {
  return request(`/api/jobs/${encodeURIComponent(jobId)}/approve-keywords`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getBrandSnapshot(brandId: string): Promise<BrandSnapshot> {
  return request(`/api/brands/${encodeURIComponent(brandId)}`);
}
