/**
 * The interview stage (spec §3.1).
 *
 * Visual-novel layout: character on the right, focus panel on the left,
 * dialogue at the bottom. Recording, transcribing and waiting are all states
 * of *this* component — the spec requires no navigation between them, which
 * also preserves the TTS autoplay activation granted back on the prepare page.
 *
 * Flow per question:
 *   read aloud -> (timer starts on first playback) -> record or type
 *   -> edit transcript -> submit -> next question
 */

import { useEffect, useRef, useState, type ReactElement } from 'react';

// Imported rather than referenced from public/ so Vite fingerprints it and
// resolves the URL correctly under both the dev server and the packaged
// app:// protocol.
import interviewBackground from '../assets/interview-bg.png';
import { CharacterStage, type CharacterState } from '../components/CharacterStage';
import { DialogBox } from '../components/DialogBox';
import { FocusPanel } from '../components/FocusPanel';
import { StatusBar } from '../components/StatusBar';
import { Waveform } from '../components/Waveform';
import { TranscriptEditor } from '../features/interview/TranscriptEditor';
import { useCountdown } from '../features/interview/useCountdown';
import { useInterviewSession } from '../features/interview/useInterviewSession';
import type { SpeechSynthesisApi } from '../features/interview/useSpeechSynthesis';
import { useRecorder } from '../features/interview/useRecorder';
import { useSpaceToSkip } from '../features/interview/useSpaceToSkip';
import { ApiError, api } from '../lib/api/client';
import type { SessionView } from '../lib/api/types';

type Phase = 'reading' | 'answering' | 'transcribing' | 'submitting';

interface Props {
  initialSession: SessionView;
  speech: SpeechSynthesisApi;
  /** Called once the session reaches `finished`. */
  onFinished: () => void;
  onRestart: () => void;
}

export function InterviewPage({
  initialSession,
  speech,
  onFinished,
  onRestart,
}: Props): ReactElement {
  const {
    session,
    syncedAt,
    busy,
    error,
    needsRetry,
    submitAnswer,
    retryNextQuestion,
    endEarly,
    startSession,
  } = useInterviewSession(initialSession);

  const [phase, setPhase] = useState<Phase>('reading');
  const [transcript, setTranscript] = useState('');
  const [fromSpeech, setFromSpeech] = useState(false);
  const [typingMode, setTypingMode] = useState(false);
  const [hint, setHint] = useState<string | null>(null);

  const question = session.current_question;
  const questionId = question?.id ?? null;
  const remaining = useCountdown(session.expires_at, session.server_now, syncedAt);

  // Calling the latest `speak` without making it an effect dependency —
  // otherwise the hook object's identity would re-trigger playback.
  const speakRef = useRef(speech.speak);
  speakRef.current = speech.speak;
  const spokenQuestionIdRef = useRef<string | null>(null);
  const startSessionRef = useRef(startSession);
  startSessionRef.current = startSession;
  const statusRef = useRef(session.status);
  statusRef.current = session.status;

  const transcribe = async (blob: Blob | null): Promise<void> => {
    if (!blob) {
      setHint('没有录到声音，请重试或直接输入文字。');
      return;
    }
    setPhase('transcribing');
    try {
      const result = await api.transcribe(blob);
      if (result.is_empty) {
        setHint('没有识别到内容，请重试或直接输入文字。');
        return;
      }
      setTranscript(result.text);
      // Spec §F3: the transcript is a draft the user must confirm.
      setFromSpeech(true);
      setHint(null);
    } catch (cause) {
      setHint(
        cause instanceof ApiError
          ? cause.message
          : '转写失败，请重试或直接输入文字作答。',
      );
    } finally {
      setPhase('answering');
    }
  };

  const recorder = useRecorder({
    maxSeconds: session.limits.max_answer_seconds,
    onMaxReached: (blob) => {
      // The cap stops the recorder but keeps the audio — spec §4.2.
      setHint('已达到单次录音上限，请检查转写内容后提交。');
      void transcribe(blob);
    },
  });

  // Space cuts the read-out short and goes straight to answering. `speaking`
  // is included because 重播 can restart the audio during the answer phase, and
  // space should stop that too rather than doing nothing.
  useSpaceToSkip(phase === 'reading' || speech.speaking, speech.cancel);

  // Read each new question aloud exactly once.
  useEffect(() => {
    if (!question || question.answered_at !== null) return;
    if (spokenQuestionIdRef.current === questionId) return;
    spokenQuestionIdRef.current = questionId;

    setTranscript('');
    setFromSpeech(false);
    setTypingMode(false);
    setHint(null);
    setPhase('reading');

    void speakRef
      .current(question.text, {
        onStart: () => {
          // The countdown is anchored to the moment question 1 is heard, not
          // to when the session was created or this request arrived.
          if (statusRef.current === 'created') {
            void startSessionRef.current(new Date().toISOString());
          }
        },
      })
      .then(() => setPhase('answering'));
  }, [questionId, question]);

  useEffect(() => {
    if (session.status === 'finished') onFinished();
  }, [session.status, onFinished]);

  const handleToggleRecord = async (): Promise<void> => {
    if (recorder.recording) {
      setPhase('transcribing');
      await transcribe(await recorder.stop());
    } else {
      recorder.clearError();
      setHint(null);
      await recorder.start();
    }
  };

  const handleSubmit = async (): Promise<void> => {
    setPhase('submitting');
    setHint(null);
    try {
      await submitAnswer(transcript);
    } finally {
      setPhase('answering');
    }
  };

  const stageState: CharacterState = speech.speaking
    ? 'speaking'
    : recorder.recording
      ? 'listening'
      : phase === 'submitting' || phase === 'transcribing'
        ? 'thinking'
        : 'idle';

  const recordDisabled =
    phase === 'reading' ||
    phase === 'transcribing' ||
    phase === 'submitting' ||
    busy ||
    !recorder.supported;

  return (
    <div className="page page--interview">
      {/* Fixed and full-bleed, so the scene is not inset by the page's
          max-width and padding. The scrim that keeps text readable over it
          lives in CSS. */}
      <div
        className="stage-backdrop"
        style={{ backgroundImage: `url(${interviewBackground})` }}
        aria-hidden="true"
      />

      <StatusBar
        roleLabel="模拟面试"
        mode={session.mode}
        questionCount={session.question_count}
        questionLimit={session.question_limit}
        secondsRemaining={remaining}
        shouldWarnTime={session.should_warn_time}
        muted={speech.muted}
        onToggleMute={speech.toggleMute}
        onEnd={() => void endEarly()}
        ending={busy}
      />

      {speech.blocked && (
        <button
          type="button"
          className="notice notice--action"
          onClick={() => {
            // Must be a real user gesture to lift the autoplay block.
            speech.unlock();
            if (question) void speech.speak(question.text);
          }}
        >
          浏览器拦截了自动播放，点击这里启用声音（也可以继续用文字作答）
        </button>
      )}

      {session.should_warn_time && remaining !== null && (
        <p className="notice notice--warn">时间即将结束，当前这道题提交后会生成反馈。</p>
      )}

      {!speech.hasChineseVoice && speech.supported && (
        <p className="notice notice--warn">系统未安装中文语音，题目将以文字显示。</p>
      )}

      {question?.rationale.includes('备用问题') && (
        <p className="notice notice--warn">DeepSeek 暂时未响应，已用岗位和简历内容生成备用问题，可继续面试。</p>
      )}

      <div className="stage-layout">
        <FocusPanel
          jdPoint={question?.focus_jd_point ?? ''}
          resumePoint={question?.focus_resume_point ?? ''}
          materialMatch={session.material_match}
          coveredIds={session.questions.map((item) => item.requirement_id ?? '')}
        />
        {/* The scene art already contains the interviewer, so no portrait is
            drawn here — this column just reserves her space. */}
        <CharacterStage state={stageState} showPlaceholder={false} />
      </div>

      <DialogBox
        speakerName="面试官"
        questionKind={question ? question.category === 'technical' ? `八股技术题 · ${question.reference_document_ids?.length ? '题库参考' : '自主生成'}` : '项目题' : undefined}
        text={question?.text ?? '面试已结束。'}
        speaking={speech.speaking}
        isFollowup={question?.is_followup ?? false}
        muted={speech.muted}
        canReplay={Boolean(question)}
        onReplay={() => {
          if (question) void speech.speak(question.text);
        }}
        onSkip={speech.cancel}
      >
        {error && <p className="notice notice--error">{error}</p>}

        {needsRetry && (
          <div className="notice notice--warn">
            回答已保存，但下一题生成失败。
            <button
              type="button"
              className="button button--ghost button--small"
              onClick={() => void retryNextQuestion()}
              disabled={busy}
            >
              重试生成下一题
            </button>
          </div>
        )}

        {phase === 'reading' && (
          <p className="dialog__status">正在语音提问，按空格跳过，播报结束后即可作答。</p>
        )}

        {phase === 'transcribing' && <p className="dialog__status">正在转写录音…</p>}
        {phase === 'submitting' && <p className="dialog__status">正在提交并生成下一题…</p>}

        {question && !needsRetry && phase !== 'reading' && (
          <>
            {recorder.recording && (
              <div className="record-live">
                <Waveform levels={recorder.levels} active />
                <span className="record-live__timer">
                  {recorder.seconds}s / {session.limits.max_answer_seconds}s
                </span>
              </div>
            )}

            {!recorder.recording && !typingMode && (
              <div className="answer-actions">
                <button
                  type="button"
                  className="button button--record"
                  onClick={() => void handleToggleRecord()}
                  disabled={recordDisabled}
                >
                  {recorder.supported ? '开始录音' : '当前环境无法录音'}
                </button>
                <button
                  type="button"
                  className="button button--ghost"
                  onClick={() => setTypingMode(true)}
                  disabled={phase === 'transcribing' || phase === 'submitting'}
                >
                  直接打字作答
                </button>
              </div>
            )}

            {recorder.recording && (
              <button
                type="button"
                className="button button--primary"
                onClick={() => void handleToggleRecord()}
              >
                结束录音
              </button>
            )}

            {recorder.error && <p className="notice notice--error">{recorder.error}</p>}

            {!recorder.recording && (typingMode || transcript) && (
              <>
                {!typingMode && (
                  <button
                    type="button"
                    className="button button--ghost button--small"
                    onClick={() => {
                      setTranscript('');
                      setFromSpeech(false);
                      recorder.discard();
                    }}
                  >
                    重新录制
                  </button>
                )}
                <TranscriptEditor
                  value={transcript}
                  onChange={setTranscript}
                  onSubmit={() => void handleSubmit()}
                  fromSpeech={fromSpeech}
                  busy={phase === 'submitting' || busy}
                  disabled={phase === 'transcribing'}
                  hint={hint ?? undefined}
                />
              </>
            )}
          </>
        )}

        {session.can_ask_next && !needsRetry && (
          <button
            type="button"
            className="button button--primary"
            onClick={() => void retryNextQuestion()}
            disabled={busy}
          >
            {busy ? '生成中…' : '获取下一题'}
          </button>
        )}
      </DialogBox>

      <div className="page__foot">
        <button type="button" className="button button--ghost button--small" onClick={onRestart}>
          退出，稍后继续
        </button>
      </div>
    </div>
  );
}
