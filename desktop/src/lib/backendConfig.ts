import type { HealthResponse } from './api/types';

const STORAGE_KEY = 'mirror.backend-base-url.v1';

/** Matches infra/compose.yaml's default host binding. */
export const DOCKER_BACKEND_URL = 'http://127.0.0.1:8000';

/**
 * An installer/operator may provide a different default, while an ordinary
 * installation stays aligned with the bundled Docker deployment.
 */
export const DEFAULT_BACKEND_URL =
  window.desktop?.apiBaseUrl ??
  (import.meta.env.VITE_API_BASE_URL as string | undefined) ??
  DOCKER_BACKEND_URL;

export function normalizeBackendUrl(value: string): string {
  const trimmed = value.trim();
  if (!trimmed) return DEFAULT_BACKEND_URL;

  const withScheme = /^[a-z][a-z\d+.-]*:\/\//i.test(trimmed)
    ? trimmed
    : `http://${trimmed}`;
  let parsed: URL;
  try {
    parsed = new URL(withScheme);
  } catch {
    throw new Error('后端地址格式不正确。');
  }
  if (!['http:', 'https:'].includes(parsed.protocol)) {
    throw new Error('后端地址只支持 HTTP 或 HTTPS。');
  }
  if (!parsed.hostname || parsed.username || parsed.password) {
    throw new Error('后端地址不能包含账号密码。');
  }
  if (parsed.search || parsed.hash) {
    throw new Error('后端地址不能包含查询参数或锚点。');
  }

  const path = parsed.pathname === '/' ? '' : parsed.pathname.replace(/\/+$/, '');
  return `${parsed.origin}${path}`;
}

export function getSavedBackendUrl(): string {
  try {
    return window.localStorage.getItem(STORAGE_KEY) ?? '';
  } catch {
    return '';
  }
}

export function getBackendUrl(): string {
  const saved = getSavedBackendUrl();
  if (!saved) return DEFAULT_BACKEND_URL;
  try {
    return normalizeBackendUrl(saved);
  } catch {
    return DEFAULT_BACKEND_URL;
  }
}

export function saveBackendUrl(value: string): string {
  const normalized = normalizeBackendUrl(value);
  try {
    if (!value.trim() || normalized === DEFAULT_BACKEND_URL) {
      window.localStorage.removeItem(STORAGE_KEY);
    } else {
      window.localStorage.setItem(STORAGE_KEY, normalized);
    }
  } catch {
    throw new Error('无法保存客户端配置，请检查应用数据目录权限。');
  }
  return normalized;
}

export function resetBackendUrl(): string {
  try {
    window.localStorage.removeItem(STORAGE_KEY);
  } catch {
    throw new Error('无法恢复默认地址，请检查应用数据目录权限。');
  }
  return DEFAULT_BACKEND_URL;
}

export async function probeBackend(value: string): Promise<HealthResponse> {
  const baseUrl = normalizeBackendUrl(value);
  let response: Response;
  try {
    response = await fetch(`${baseUrl}/health`, {
      signal: AbortSignal.timeout(8000),
    });
  } catch {
    throw new Error(`无法连接后端（${baseUrl}）。`);
  }
  if (!response.ok) {
    throw new Error(`后端健康检查失败（HTTP ${response.status}）。`);
  }
  const health = await response.json() as HealthResponse;
  if (health.status !== 'ok') {
    throw new Error('目标服务不是可用的 MIRROR 后端。');
  }
  return health;
}
