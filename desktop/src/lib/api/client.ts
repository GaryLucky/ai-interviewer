/**
 * Typed client for the FastAPI backend.
 *
 * One base URL, resolved in priority order: what the Electron main process
 * injected, then a build-time VITE_ variable, then the local default. That
 * ordering is what lets a packaged build be pointed at another backend
 * without rebuilding the renderer.
 */

import type {
  AnswerOutcomeView,
  CreateSessionBody,
  ExtractResponse,
  HealthResponse,
  InterviewReport,
  ModelConfigResponse,
  ModelConfigUpdate,
  ModelTestResult,
  SessionView,
  SessionHistoryPage,
  TranscribeResponse,
  VoiceConfigResponse,
  VoiceConfigUpdate,
  StorageConfigResponse,
  StorageConfigUpdate,
  MaterialKind,
  MaterialPage,
  SavedMaterial,
  QuestionBankSummary,
  QuestionBankDetail,
} from './types';
import { getBackendUrl } from '../backendConfig';

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code: string,
    readonly details?: Record<string, unknown>,
  ) {
    super(message);
    this.name = 'ApiError';
  }

  /** True when retrying the same call could plausibly succeed. */
  get isRetryable(): boolean {
    return this.status === 0 || this.status >= 500 || this.status === 429;
  }
}

interface ErrorEnvelope {
  error?: { code?: string; message?: string; details?: Record<string, unknown> };
}

/**
 * Ceiling on one request, so a wedged upstream cannot leave the UI spinning
 * forever with no way out.
 *
 * Must stay above the backend's own worst case, which is now per call site
 * (see `prompts.py`): the report allows 4 attempts x 60s plus backoff ≈ 254s.
 * Below that the client would abandon a request the server is still
 * legitimately retrying — double-charging the work and leaving an orphaned
 * session update.
 */
const REQUEST_TIMEOUT_MS = 300_000;

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const apiBase = getBackendUrl();
  let response: Response;
  try {
    response = await fetch(`${apiBase}${path}`, {
      ...init,
      signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
    });
  } catch (cause) {
    const timedOut = cause instanceof DOMException && cause.name === 'TimeoutError';
    throw new ApiError(
      timedOut
        ? `等待后端响应超过 ${REQUEST_TIMEOUT_MS / 1000} 秒。模型服务可能正忙，请重试。`
        : `无法连接后端服务（${apiBase}）。请确认后端已启动。`,
      0,
      timedOut ? 'timeout' : 'network_error',
    );
  }

  if (!response.ok) {
    // The backend always answers errors with the same envelope, so a parse
    // failure here means something upstream of the app replied.
    const body = (await response.json().catch(() => null)) as ErrorEnvelope | null;
    throw new ApiError(
      body?.error?.message ?? `请求失败（HTTP ${response.status}）`,
      response.status,
      body?.error?.code ?? 'unknown_error',
      body?.error?.details,
    );
  }

  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

/** Binary variant used by local speech synthesis. */
async function requestBlob(
  path: string,
  init: RequestInit,
  signal?: AbortSignal,
): Promise<Blob> {
  const apiBase = getBackendUrl();
  let response: Response;
  try {
    response = await fetch(`${apiBase}${path}`, {
      ...init,
      signal: signal ?? AbortSignal.timeout(REQUEST_TIMEOUT_MS),
    });
  } catch (cause) {
    // Preserve an explicit cancellation so the speech hook can distinguish a
    // user pressing "skip" from an actual backend failure.
    if (cause instanceof DOMException && cause.name === 'AbortError') throw cause;
    const timedOut = cause instanceof DOMException && cause.name === 'TimeoutError';
    throw new ApiError(
      timedOut ? '等待语音合成超时。' : `无法连接后端服务（${apiBase}）。`,
      0,
      timedOut ? 'timeout' : 'network_error',
    );
  }

  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as ErrorEnvelope | null;
    throw new ApiError(
      body?.error?.message ?? `请求失败（HTTP ${response.status}）`,
      response.status,
      body?.error?.code ?? 'unknown_error',
      body?.error?.details,
    );
  }
  return response.blob();
}

function jsonInit(method: string, body: unknown): RequestInit {
  return {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  };
}

export const api = {
  get baseUrl(): string {
    return getBackendUrl();
  },

  health(): Promise<HealthResponse> {
    return request<HealthResponse>('/health');
  },

  listMaterials(kind: MaterialKind, offset = 0): Promise<MaterialPage> {
    const query = new URLSearchParams({ kind, limit: '50', offset: String(offset) });
    return request<MaterialPage>(`/api/v1/materials/library?${query}`);
  },

  getMaterial(id: string): Promise<SavedMaterial> {
    return request<SavedMaterial>(`/api/v1/materials/library/${id}`);
  },

  listQuestionBanks(): Promise<{ items: QuestionBankSummary[] }> { return request('/api/v1/question-banks'); },
  createQuestionBank(title: string): Promise<QuestionBankSummary> { return request('/api/v1/question-banks', jsonInit('POST', { title })); },
  getQuestionBank(id: string): Promise<QuestionBankDetail> { return request(`/api/v1/question-banks/${encodeURIComponent(id)}`); },
  renameQuestionBank(id: string, title: string): Promise<QuestionBankSummary> { return request(`/api/v1/question-banks/${encodeURIComponent(id)}`, jsonInit('PATCH', { title })); },
  deleteQuestionBank(id: string): Promise<void> { return request(`/api/v1/question-banks/${encodeURIComponent(id)}`, { method: 'DELETE' }); },
  uploadBankDocument(id: string, file: File): Promise<{ id: string; filename: string; warnings: string[] }> {
    const form = new FormData(); form.append('file', file);
    return request(`/api/v1/question-banks/${encodeURIComponent(id)}/documents`, { method: 'POST', body: form });
  },
  deleteBankDocument(bankId: string, documentId: string): Promise<void> { return request(`/api/v1/question-banks/${encodeURIComponent(bankId)}/documents/${encodeURIComponent(documentId)}`, { method: 'DELETE' }); },

  getMaterialSource(id: string): Promise<Blob> {
    return requestBlob(`/api/v1/materials/library/${encodeURIComponent(id)}/source`, { method: 'GET' });
  },

  saveMaterial(kind: MaterialKind, title: string, text: string): Promise<SavedMaterial> {
    return request<SavedMaterial>('/api/v1/materials/library', jsonInit('POST', { kind, title, text }));
  },

  uploadMaterial(kind: MaterialKind, file: File): Promise<{ material: SavedMaterial; warnings: string[] }> {
    const form = new FormData();
    form.append('kind', kind);
    form.append('file', file);
    return request('/api/v1/materials/library/upload', { method: 'POST', body: form });
  },

  renameMaterial(id: string, title: string): Promise<SavedMaterial> {
    return request<SavedMaterial>(`/api/v1/materials/library/${id}`, jsonInit('PATCH', { title }));
  },

  deleteMaterial(id: string): Promise<void> {
    return request<void>(`/api/v1/materials/library/${id}`, { method: 'DELETE' });
  },

  extractResume(file: File): Promise<ExtractResponse> {
    const form = new FormData();
    form.append('file', file);
    return request<ExtractResponse>('/api/v1/resumes/extract', {
      method: 'POST',
      body: form,
    });
  },

  /**
   * Read a job description out of a screenshot.
   *
   * Backed by a vision call server-side. Returns 501 when the configured
   * model has no image support, so the UI can keep the paste box as the
   * primary path.
   */
  extractJdImage(file: File): Promise<ExtractResponse> {
    const form = new FormData();
    form.append('file', file);
    return request<ExtractResponse>('/api/v1/materials/extract-image', {
      method: 'POST',
      body: form,
    });
  },

  createSession(body: CreateSessionBody): Promise<SessionView> {
    return request<SessionView>('/api/v1/interviews', jsonInit('POST', body));
  },

  getSession(id: string): Promise<SessionView> {
    return request<SessionView>(`/api/v1/interviews/${id}`);
  },

  listSessions(limit = 30, offset = 0): Promise<SessionHistoryPage> {
    const query = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    return request<SessionHistoryPage>(`/api/v1/interviews/history?${query}`);
  },

  /**
   * @param clientStartedAt when question 1 actually began playing. The server
   * clamps it, so a wrong local clock cannot buy extra time.
   */
  startSession(id: string, clientStartedAt: string): Promise<SessionView> {
    return request<SessionView>(
      `/api/v1/interviews/${id}/start`,
      jsonInit('POST', { client_started_at: clientStartedAt }),
    );
  },

  submitAnswer(
    id: string,
    questionId: string,
    answerText: string,
  ): Promise<AnswerOutcomeView> {
    return request<AnswerOutcomeView>(
      `/api/v1/interviews/${id}/answers`,
      jsonInit('POST', { question_id: questionId, answer_text: answerText }),
    );
  },

  /** Also the retry path when generation failed after an answer was saved. */
  nextQuestion(id: string): Promise<SessionView> {
    return request<SessionView>(`/api/v1/interviews/${id}/next-question`, {
      method: 'POST',
    });
  },

  endSession(id: string): Promise<SessionView> {
    return request<SessionView>(`/api/v1/interviews/${id}/end`, { method: 'POST' });
  },

  /** Idempotent — repeated calls return the same stored report. */
  getReport(id: string): Promise<InterviewReport> {
    return request<InterviewReport>(`/api/v1/interviews/${id}/report`, { method: 'POST' });
  },

  /** Permanently deletes the finished interview together with its report. */
  deleteReport(id: string): Promise<void> {
    return request<void>(`/api/v1/interviews/${id}/report`, { method: 'DELETE' });
  },

  /* ------------------------------------------------------ model config */

  getModelConfig(): Promise<ModelConfigResponse> {
    return request<ModelConfigResponse>('/api/v1/settings/model');
  },

  /**
   * Persist and apply a model configuration. Takes effect immediately — the
   * backend rebuilds its provider, so no restart is needed.
   */
  saveModelConfig(body: ModelConfigUpdate): Promise<ModelConfigResponse> {
    return request<ModelConfigResponse>(
      '/api/v1/settings/model',
      jsonInit('PUT', body),
    );
  },

  /** Probe a configuration without saving it. */
  testModelConfig(body: ModelConfigUpdate): Promise<ModelTestResult> {
    return request<ModelTestResult>(
      '/api/v1/settings/model/test',
      jsonInit('POST', body),
    );
  },

  /** Drop the saved config and fall back to backend/.env. */
  resetModelConfig(): Promise<ModelConfigResponse> {
    return request<ModelConfigResponse>('/api/v1/settings/model', {
      method: 'DELETE',
    });
  },

  getVoiceConfig(): Promise<VoiceConfigResponse> {
    return request<VoiceConfigResponse>('/api/v1/settings/voice');
  },

  saveVoiceConfig(body: VoiceConfigUpdate): Promise<VoiceConfigResponse> {
    return request<VoiceConfigResponse>(
      '/api/v1/settings/voice',
      jsonInit('PUT', body),
    );
  },

  resetVoiceConfig(): Promise<VoiceConfigResponse> {
    return request<VoiceConfigResponse>('/api/v1/settings/voice', {
      method: 'DELETE',
    });
  },

  previewVoice(body: VoiceConfigUpdate, text: string): Promise<Blob> {
    return requestBlob(
      '/api/v1/settings/voice/preview',
      jsonInit('POST', { config: body, text }),
    );
  },

  getStorageConfig(): Promise<StorageConfigResponse> {
    return request<StorageConfigResponse>('/api/v1/settings/storage');
  },

  saveStorageConfig(body: StorageConfigUpdate): Promise<StorageConfigResponse> {
    return request<StorageConfigResponse>(
      '/api/v1/settings/storage',
      jsonInit('PUT', body),
    );
  },

  resetStorageConfig(): Promise<StorageConfigResponse> {
    return request<StorageConfigResponse>('/api/v1/settings/storage', {
      method: 'DELETE',
    });
  },

  transcribe(blob: Blob): Promise<TranscribeResponse> {
    const form = new FormData();
    form.append('file', blob, 'answer.webm');
    return request<TranscribeResponse>('/api/v1/speech/transcribe', {
      method: 'POST',
      body: form,
    });
  },

  synthesizeSpeech(text: string, signal?: AbortSignal): Promise<Blob> {
    return requestBlob(
      '/api/v1/speech/synthesize',
      jsonInit('POST', { text }),
      signal,
    );
  },
};
