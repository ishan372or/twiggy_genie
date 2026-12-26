import type { AuthResponse } from '../types'

const normalizeUrl = (value: string | undefined, devFallback: string): string => {
  const trimmed = (value || '').trim().replace(/\/+$/, '')
  if (trimmed) return trimmed
  return import.meta.env.DEV ? devFallback : ''
}

export const API_BASE_URL = normalizeUrl(import.meta.env.VITE_API_BASE_URL, 'http://localhost:8000')
export const AGENT_API_URL = normalizeUrl(import.meta.env.VITE_AGENT_API_URL, 'http://localhost:8002')

export class ApiError extends Error {
  status: number
  detail: string
  constructor(status: number, detail: string) { super(detail); this.status = status; this.detail = detail }
}

function token() { return sessionStorage.getItem('twiggy_token') }

async function request<T>(base: string, path: string, options: RequestInit = {}): Promise<T> {
  if (!base) {
    throw new ApiError(0, 'Service URL is not configured. Check VITE_API_BASE_URL and VITE_AGENT_API_URL.')
  }
  const headers = new Headers(options.headers)
  headers.set('Content-Type', 'application/json')
  const currentToken = token()
  if (currentToken) headers.set('Authorization', `Bearer ${currentToken}`)
  const response = await fetch(`${base}${path}`, { ...options, headers })
  if (!response.ok) {
    if (response.status === 401 || response.status === 403) {
      sessionStorage.clear()
      window.dispatchEvent(new Event('twiggy:auth-expired'))
    }
    let detail = response.status === 401 || response.status === 403 ? 'Your session has expired. Please sign in again.' : 'Something went wrong.'
    try { const body = await response.json(); detail = typeof body.detail === 'string' ? body.detail : detail } catch { /* non-json error */ }
    throw new ApiError(response.status, detail)
  }
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

export const api = {
  get: <T>(path: string) => request<T>(API_BASE_URL, path),
  post: <T>(path: string, body?: unknown) => request<T>(API_BASE_URL, path, { method: 'POST', body: body === undefined ? undefined : JSON.stringify(body) }),
  put: <T>(path: string, body: unknown) => request<T>(API_BASE_URL, path, { method: 'PUT', body: JSON.stringify(body) }),
  delete: <T>(path: string) => request<T>(API_BASE_URL, path, { method: 'DELETE' }),
}
export const agentApi = { post: <T>(path: string, body: unknown) => request<T>(AGENT_API_URL, path, { method: 'POST', body: JSON.stringify(body) }) }

export const authApi = {
  login: (body: { email: string; password: string }) => api.post<AuthResponse>('/api/auth/login', body),
  signup: (body: { email: string; password: string; diet: string; allergens: string[]; default_budget: number | null; address: string | null; city: string }) => api.post<AuthResponse>('/api/auth/signup', body),
}
