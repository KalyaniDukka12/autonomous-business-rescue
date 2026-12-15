import axios, { AxiosError, type AxiosResponse } from "axios";
import type { ApiErrorBody, Paged } from "@/types/api";

export const API_BASE_URL: string = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1";
export const READ_TIMEOUT_MS = Number(import.meta.env.VITE_API_READ_TIMEOUT_MS) || 15_000;
/** Workflow run / approve / reject execute agents synchronously inside the request. */
export const WORKFLOW_TIMEOUT_MS = Number(import.meta.env.VITE_API_WORKFLOW_TIMEOUT_MS) || 120_000;

/** Normalised error for every failed request (network, timeout or backend error body). */
export class ApiError extends Error {
  status: number;
  code: string;
  details: Record<string, unknown>;
  requestId: string | null;

  constructor(status: number, code: string, message: string, details: Record<string, unknown> = {}, requestId: string | null = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
    this.requestId = requestId;
  }

  get isConflict() { return this.status === 409; }
  get isWorkflowUnavailable() { return this.code === "workflow_unavailable"; }
  get isNetwork() { return this.status === 0; }
}

function normalise(error: AxiosError<Partial<ApiErrorBody>>): ApiError {
  if (error.code === "ECONNABORTED" || error.code === "ETIMEDOUT") {
    return new ApiError(0, "timeout", `The request timed out after ${formatTimeout(error.config?.timeout ?? 0)}. The backend may still be processing it; refresh to see the latest state.`);
  }
  if (!error.response) {
    return new ApiError(0, "unreachable", `Cannot reach the backend at ${API_BASE_URL}. Is the FastAPI server running?`);
  }
  const { status, data, headers } = error.response;
  const body = (data && typeof data === "object" ? data : {}) as Partial<ApiErrorBody>;
  let message = typeof body.detail === "string" ? body.detail : `Request failed with HTTP ${status}`;
  const fieldErrors = (body.details as { errors?: { field: string; message: string }[] } | undefined)?.errors;
  if (fieldErrors?.length) {
    message += ": " + fieldErrors.map((e) => `${e.field.replace(/^body\./, "")} – ${e.message}`).join("; ");
  }
  return new ApiError(status, body.code ?? "error", message, body.details ?? {}, body.request_id ?? (headers["x-request-id"] as string | undefined) ?? null);
}

export const http = axios.create({
  baseURL: API_BASE_URL,
  timeout: READ_TIMEOUT_MS,
  headers: { "Content-Type": "application/json" },
});

http.interceptors.response.use(
  (response) => response,
  (error: AxiosError<Partial<ApiErrorBody>>) => Promise.reject(normalise(error)),
);

export async function get<T>(url: string, params?: Record<string, unknown>): Promise<T> {
  const { data } = await http.get<T>(url, { params: clean(params) });
  return data;
}

export async function getPaged<T>(url: string, params?: Record<string, unknown>): Promise<Paged<T>> {
  const response: AxiosResponse<T[]> = await http.get<T[]>(url, { params: clean(params) });
  const total = Number(response.headers["x-total-count"] ?? response.data.length);
  return { rows: response.data, total };
}

export async function post<T>(url: string, body?: unknown, options: { params?: Record<string, unknown>; long?: boolean } = {}): Promise<T> {
  const { data } = await http.post<T>(url, body, { params: clean(options.params), timeout: options.long ? WORKFLOW_TIMEOUT_MS : undefined });
  return data;
}

export async function put<T>(url: string, body?: unknown): Promise<T> {
  const { data } = await http.put<T>(url, body);
  return data;
}

function clean(params?: Record<string, unknown>) {
  if (!params) return undefined;
  return Object.fromEntries(Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== ""));
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Unexpected error";
}

function formatTimeout(ms: number) {
  return ms >= 1000 ? `${Math.round(ms / 1000)} s` : `${ms} ms`;
}
