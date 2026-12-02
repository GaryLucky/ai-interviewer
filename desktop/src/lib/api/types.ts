/**
 * Wire types, mirroring the backend Pydantic schemas.
 *
 * Kept hand-written rather than generated: the surface is small, and the
 * backend is the source of truth — each module's `schemas.py` under
 * backend/app/modules/.
 */

export type EndMode = 'by_time' | 'by_question_count';
export type InterviewFormat = 'project' | 'technical' | 'pressure';
export const INTERVIEW_FORMAT_LABELS: Record<InterviewFormat, string> = { project: '项目面', technical: '八股技术面', pressure: '压力面' };

export interface QuestionBankSummary { id: string; title: string; document_count: number; character_count: number; created_at: string; }
export interface QuestionBankDetail extends QuestionBankSummary { documents: { id: string; filename: string; character_count: number; created_at: string }[]; }

export type SessionStatus = 'created' | 'in_progress' | 'expiring' | 'finished';

export type EndReason = 'question_limit' | 'time_limit' | 'user_ended';

export interface Question {
  category?: 'project' | 'technical';
  reference_document_ids?: string[];
  id: string;
  index: number;
  text: string;
  is_followup: boolean;
  parent_question_id: string | null;
  focus_jd_point: string;
  focus_resume_point: string;
  rationale: string;
  requirement_id?: string;
  asked_at: string;
  answer_text: string | null;
  answered_at: string | null;
}

export interface SessionLimits {
  max_answer_seconds: number;
  overrun_grace_seconds: number;
  time_warning_seconds: number;
  max_followups_per_question: number;
}

export interface SessionView {
  interview_format?: InterviewFormat;
  question_bank_id?: string | null;
  question_bank_title?: string;
  id: string;
  status: SessionStatus;
  mode: EndMode;
  jd_text: string;
  resume_text: string;
  material_match?: MaterialMatch | null;
  jd_material_id?: string | null;
  resume_material_id?: string | null;
  jd_material_title?: string;
  resume_material_title?: string;
  question_count: number;
  answered_count: number;
  duration_minutes: number | null;
  question_limit: number | null;
  started_at: string | null;
  expires_at: string | null;
  overrun_deadline: string | null;
  /** Server clock at response time; used once to derive a local offset. */
  server_now: string;
  seconds_remaining: number | null;
  should_warn_time: boolean;
  current_question: Question | null;
  questions: Question[];
  end_reason: EndReason | null;
  has_report: boolean;
  can_answer: boolean;
  can_ask_next: boolean;
  limits: SessionLimits;
}

export interface RequirementMatch {
  id: string;
  competency: string;
  jd_requirement: string;
  priority: 'high' | 'medium' | 'low';
  resume_evidence: string[];
  evidence_status: 'evidence_found' | 'partial_evidence' | 'no_evidence';
  verification_points: string[];
}

export interface MaterialMatch {
  status: 'ready' | 'unavailable' | 'offline';
  requirements: RequirementMatch[];
  model: string;
  warnings: string[];
}

export interface SessionHistoryItem {
  id: string;
  status: SessionStatus;
  mode: EndMode;
  created_at: string;
  started_at: string | null;
  ended_at: string | null;
  question_count: number;
  answered_count: number;
  duration_minutes: number | null;
  question_limit: number | null;
  end_reason: EndReason | null;
  has_report: boolean;
  jd_preview: string;
}

export interface SessionHistoryPage {
  items: SessionHistoryItem[];
  has_more: boolean;
  next_offset: number | null;
}

export interface AnswerOutcomeView {
  session: SessionView;
  finished: boolean;
  next_question: Question | null;
}

export interface HealthResponse {
  status: string;
  app: string;
  llm_provider: string;
  /** False when the configured model cannot read images. */
  llm_supports_images: boolean;
  stt_provider: string;
  tts_provider: string;
  session_storage: 'sqlite' | 'postgres';
  configured_session_storage: 'sqlite' | 'postgres';
  storage_fallback_reason: string;
  max_answer_seconds: number;
}

/**
 * Result of turning an uploaded file or image into text.
 *
 * Used for both resume files and JD screenshots — the backend answers both
 * with the same shape, and `model` is only populated by the image path.
 */
export interface ExtractResponse {
  text: string;
  warnings: string[];
  filename: string;
  character_count: number;
  needs_manual_input: boolean;
  model?: string;
}

export interface TranscribeResponse {
  text: string;
  provider: string;
  language: string | null;
  duration_seconds: number | null;
  is_empty: boolean;
}

export type MatchSource = 'resume' | 'answer' | 'insufficient';

export interface JobMatchPoint {
  jd_requirement: string;
  evidence: string;
  source: MatchSource;
}

export interface AnswerHighlight {
  question: string;
  highlight: string;
}

export interface Improvement {
  issue: string;
  suggestion: string;
}

export interface QAReviewItem {
  index: number;
  question: string;
  answer: string;
  is_followup: boolean;
}

export interface InterviewReport {
  job_match_points: JobMatchPoint[];
  answer_highlights: AnswerHighlight[];
  improvements: Improvement[];
  action_items: string[];
  qa_review: QAReviewItem[];
  insufficient_material: boolean;
  insufficient_reason: string;
  generated_at: string;
  model: string;
  cached: boolean;
}

export interface CreateSessionBody {
  interview_format?: InterviewFormat;
  question_bank_id?: string;
  jd_text?: string;
  resume_text?: string;
  jd_material_id?: string;
  resume_material_id?: string;
  mode: EndMode;
  duration_minutes?: number;
  question_limit?: number;
}

export type MaterialKind = 'resume' | 'jd';

export interface MaterialSummary {
  id: string;
  kind: MaterialKind;
  title: string;
  source_filename: string;
  character_count: number;
  preview: string;
  created_at: string;
  updated_at: string;
}

export interface SavedMaterial {
  id: string;
  kind: MaterialKind;
  title: string;
  text: string;
  source_filename: string;
  has_source_file?: boolean;
  created_at: string;
  updated_at: string;
}

export interface MaterialPage {
  items: MaterialSummary[];
  has_more: boolean;
  next_offset: number | null;
}

/* ---------------------------------------------------------- model config */

export type LlmProvider =
  | 'echo'
  | 'anthropic'
  | 'deepseek'
  | 'openai'
  | 'openai_compatible';

export interface ProviderPreset {
  id: LlmProvider;
  label: string;
  default_base_url: string;
  default_model: string;
  model_required: boolean;
}

export interface ModelConfigResponse {
  provider: LlmProvider;
  model: string;
  base_url: string;
  /** There is a key loaded. The key itself is never sent to the client. */
  api_key_set: boolean;
  /** Last four characters, so the user can tell which key is active. */
  api_key_hint: string;
  supports_images: boolean;
  supports_images_overridden: boolean;
  request_timeout_seconds: number;
  max_attempts: number;
  default_effort: string;
  overridden_by_file: boolean;
  config_path: string;
  presets: ProviderPreset[];
}

export interface ModelConfigUpdate {
  provider: LlmProvider;
  model: string;
  base_url: string;
  /** Omit or leave empty to keep the stored key unchanged. */
  api_key?: string;
  supports_images?: boolean | null;
  request_timeout_seconds?: number;
  max_attempts?: number;
  default_effort?: string;
}

export interface ModelTestResult {
  ok: boolean;
  elapsed_seconds: number;
  model: string;
  message: string;
}

/* ----------------------------------------------------------- voice config */

export type VoiceProvider = 'melo' | 'piper' | 'browser';

export interface VoiceConfigUpdate {
  provider: VoiceProvider;
  model_path: string;
  speed: number;
}

export interface VoiceConfigResponse extends VoiceConfigUpdate {
  overridden_by_file: boolean;
  config_path: string;
}

/* --------------------------------------------------------- storage config */

export type StorageProvider = 'sqlite' | 'postgres';

export interface StorageConfigUpdate {
  provider: StorageProvider;
  sqlite_database_path: string;
  /** Write-only. Empty/omitted keeps the configured PostgreSQL URL. */
  database_url?: string;
}

export interface StorageConfigResponse {
  configured_storage: StorageProvider;
  active_storage: StorageProvider;
  sqlite_database_path: string;
  sqlite_resolved_path: string;
  database_url_set: boolean;
  database_host_hint: string;
  database_url_source: 'configured' | 'infra_env' | 'none';
  fallback_reason: string;
  overridden_by_file: boolean;
  config_path: string;
}
