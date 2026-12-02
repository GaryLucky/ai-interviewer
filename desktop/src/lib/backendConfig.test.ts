import { beforeEach, describe, expect, it, vi } from 'vitest';

import {
  DOCKER_BACKEND_URL,
  getBackendUrl,
  getSavedBackendUrl,
  normalizeBackendUrl,
  probeBackend,
  resetBackendUrl,
  saveBackendUrl,
} from './backendConfig';

beforeEach(() => {
  window.localStorage.clear();
  vi.unstubAllGlobals();
});

describe('backend client configuration', () => {
  it('uses the Docker backend address when the user leaves it empty', () => {
    expect(getBackendUrl()).toBe(DOCKER_BACKEND_URL);
    expect(saveBackendUrl('   ')).toBe(DOCKER_BACKEND_URL);
    expect(getSavedBackendUrl()).toBe('');
  });

  it('normalises and persists a custom address', () => {
    expect(saveBackendUrl('192.168.1.20:9000/')).toBe('http://192.168.1.20:9000');
    expect(getBackendUrl()).toBe('http://192.168.1.20:9000');

    expect(resetBackendUrl()).toBe(DOCKER_BACKEND_URL);
    expect(getBackendUrl()).toBe(DOCKER_BACKEND_URL);
  });

  it('rejects unsafe or ambiguous addresses', () => {
    expect(() => normalizeBackendUrl('ftp://example.com')).toThrow('HTTP');
    expect(() => normalizeBackendUrl('http://user:pass@example.com')).toThrow('账号密码');
    expect(() => normalizeBackendUrl('https://example.com?token=secret')).toThrow('查询参数');
  });

  it('tests the selected server through its health endpoint', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({
      status: 'ok',
      app: 'MIRROR',
      session_storage: 'postgres',
    }), { status: 200, headers: { 'Content-Type': 'application/json' } }));
    vi.stubGlobal('fetch', fetchMock);

    const health = await probeBackend('https://api.example.com/');

    expect(health.app).toBe('MIRROR');
    expect(fetchMock).toHaveBeenCalledWith(
      'https://api.example.com/health',
      expect.objectContaining({ signal: expect.anything() }),
    );
  });
});
