import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { ApiError, api } from './client';
import { saveBackendUrl } from '../backendConfig';

const fetchMock = vi.fn();

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

beforeEach(() => {
  window.localStorage.clear();
  vi.stubGlobal('fetch', fetchMock);
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('api client', () => {
  it('parses a successful response', async () => {
    fetchMock.mockResolvedValue(
      jsonResponse({
        status: 'ok',
        app: 'AI 面试官',
        llm_provider: 'echo',
        llm_supports_images: false,
        stt_provider: 'disabled',
        tts_provider: 'browser',
        max_answer_seconds: 120,
      }),
    );

    const health = await api.health();

    expect(health.llm_provider).toBe('echo');
    expect(fetchMock).toHaveBeenCalledWith(
      'http://127.0.0.1:8000/health',
      expect.objectContaining({ signal: expect.anything() }),
    );
  });

  it('uses a newly saved backend address without restarting the client', async () => {
    fetchMock.mockResolvedValue(jsonResponse({ status: 'ok', app: 'remote' }));
    saveBackendUrl('https://api.example.com/');

    await api.health();

    expect(api.baseUrl).toBe('https://api.example.com');
    expect(fetchMock).toHaveBeenLastCalledWith(
      'https://api.example.com/health',
      expect.objectContaining({ signal: expect.anything() }),
    );
  });

  it('serialises JSON bodies and posts them to the right path', async () => {
    fetchMock.mockResolvedValue(jsonResponse({ id: 's1' }));

    await api.createSession({
      jd_text: '岗位',
      resume_text: '简历',
      mode: 'by_question_count',
      question_limit: 3,
    });

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe('http://127.0.0.1:8000/api/v1/interviews');
    expect(init.method).toBe('POST');
    expect(init.headers).toEqual({ 'Content-Type': 'application/json' });
    expect(JSON.parse(String(init.body))).toMatchObject({ question_limit: 3 });
  });

  it('deletes a finished report with an empty 204 response', async () => {
    fetchMock.mockResolvedValue(new Response(null, { status: 204 }));

    await expect(api.deleteReport('session-1')).resolves.toBeUndefined();

    expect(fetchMock).toHaveBeenLastCalledWith(
      'http://127.0.0.1:8000/api/v1/interviews/session-1/report',
      expect.objectContaining({ method: 'DELETE', signal: expect.anything() }),
    );
  });

  it('turns the backend error envelope into an ApiError', async () => {
    fetchMock.mockResolvedValue(
      jsonResponse(
        {
          error: {
            code: 'invalid_request',
            message: '题数只能是 [3, 5, 8] 题。',
            details: { field: 'question_limit' },
          },
        },
        400,
      ),
    );

    await expect(
      api.createSession({
        jd_text: '岗位',
        resume_text: '简历',
        mode: 'by_question_count',
        question_limit: 4,
      }),
    ).rejects.toMatchObject({
      name: 'ApiError',
      status: 400,
      code: 'invalid_request',
      message: '题数只能是 [3, 5, 8] 题。',
      details: { field: 'question_limit' },
    });
  });

  it('falls back to a readable message when the error body is not JSON', async () => {
    fetchMock.mockResolvedValue(new Response('<html>bad gateway</html>', { status: 502 }));

    await expect(api.health()).rejects.toMatchObject({
      status: 502,
      code: 'unknown_error',
      message: '请求失败（HTTP 502）',
    });
  });

  it('reports an unreachable backend separately from an HTTP error', async () => {
    fetchMock.mockRejectedValue(new TypeError('Failed to fetch'));

    await expect(api.health()).rejects.toMatchObject({
      status: 0,
      code: 'network_error',
    });
  });

  it('distinguishes a timeout from a refused connection', async () => {
    fetchMock.mockRejectedValue(new DOMException('timed out', 'TimeoutError'));

    const failure = await api.health().catch((cause: unknown) => cause);

    expect(failure).toBeInstanceOf(ApiError);
    expect(failure).toMatchObject({ status: 0, code: 'timeout' });
    expect((failure as ApiError).message).toContain('等待后端响应超过');
  });

  it.each([
    [0, true],
    [429, true],
    [500, true],
    [502, true],
    [400, false],
    [404, false],
  ])('marks HTTP %i as retryable=%s', (status, retryable) => {
    expect(new ApiError('x', status, 'code').isRetryable).toBe(retryable);
  });
});
