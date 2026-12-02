/** Interview setup only selects saved materials and configures the pace. */
import { useState, type ReactElement } from 'react';
import '../features/interview/InterviewConsole.css';

import { InterviewLoading } from '../components/InterviewLoading';
import { ScopeCard } from '../features/interview/ScopeCard';
import { MaterialSelect } from '../features/materials/MaterialSelect';
import { InterviewFormatSelect } from '../features/interview/InterviewFormatSelect';
import { INTERVIEW_FORMAT_LABELS, type InterviewFormat } from '../lib/api/types';
import type { SpeechSynthesisApi } from '../features/interview/useSpeechSynthesis';
import { ApiError, api } from '../lib/api/client';
import type { EndMode, HealthResponse, MaterialKind, MaterialSummary, SessionHistoryItem, SessionView } from '../lib/api/types';

interface Props {
  health: HealthResponse | null;
  offline: boolean;
  connecting: boolean;
  onRecheck: () => void;
  speech: SpeechSynthesisApi;
  onStarted: (session: SessionView) => void;
  onConfigureModel: () => void;
  onManageMaterials: (kind: MaterialKind) => void;
  onManageBanks: () => void;
  recoverable: SessionHistoryItem | null;
  onResume: () => void;
}

export function HomePage({
  health, offline, connecting, onRecheck, speech, onStarted, onConfigureModel,
  onManageMaterials, onManageBanks, recoverable, onResume,
}: Props): ReactElement {
  const [resume, setResume] = useState<MaterialSummary | null>(null);
  const [jd, setJd] = useState<MaterialSummary | null>(null);
  const [mode, setMode] = useState<EndMode>('by_question_count');
  const [interviewFormat, setInterviewFormat] = useState<InterviewFormat>('project');
  const [bankId, setBankId] = useState('');
  const [bankTitle, setBankTitle] = useState('');
  const [durationMinutes, setDurationMinutes] = useState(10);
  const [questionLimit, setQuestionLimit] = useState(5);
  const [starting, setStarting] = useState(false);
  const [startingPhase, setStartingPhase] = useState<'question' | 'voice'>('question');
  const [error, setError] = useState<string | null>(null);
  const missing = [...(!resume ? ['简历'] : []), ...(!jd ? ['岗位 JD'] : [])];
  const sessionSummary = mode === 'by_time' ? `${durationMinutes} 分钟` : `${questionLimit} 道题`;
  const readyCount = Number(Boolean(resume)) + Number(Boolean(jd)) + 1;
  const connectionLabel = offline ? '服务未连接' : connecting || !health ? '检查连接中' : '服务已连接';

  const handleStart = async (): Promise<void> => {
    speech.unlock();
    if (starting || !resume || !jd) return;
    setStarting(true); setStartingPhase('question'); setError(null);
    try {
      const session = await api.createSession({
        resume_material_id: resume.id, jd_material_id: jd.id, mode,
        interview_format: interviewFormat,
        ...(interviewFormat !== 'project' && bankId ? { question_bank_id: bankId } : {}),
        ...(mode === 'by_time' ? { duration_minutes: durationMinutes } : { question_limit: questionLimit }),
      });
      setStartingPhase('voice');
      await speech.prepare(session.current_question?.text ?? '');
      onStarted(session);
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : '创建面试失败，请重试。');
    } finally { setStarting(false); }
  };

  return (
    <div className="page page--home home-console interview-console">
      {starting && <InterviewLoading summary={sessionSummary} phase={startingPhase} />}
      <header className="console-head">
        <div>
          <p className="console-head__overline">INTERVIEW STUDIO / 面试配置台</p>
          <h1 className="console-head__title">下一场面试，从这里开始。</h1>
          <p className="console-head__subtitle">连接你的经历、目标岗位与知识库，定制本场面试。</p>
        </div>
        <span className={`console-connection${offline ? ' console-connection--offline' : ''}`}><i aria-hidden="true" />{connectionLabel}</span>
      </header>
      <div className="console-notices" aria-live="polite">
        {recoverable && <div className="notice notice--resume">
          <div><strong>有一场未完成的面试</strong><span>{recoverable.jd_preview} · 已回答 {recoverable.answered_count} 题</span></div>
          <button type="button" className="button button--primary button--small" onClick={onResume}>继续面试</button>
        </div>}
        {offline && <p className="notice notice--error">无法连接后端，请确认服务已启动。
          <button type="button" className="button button--ghost button--small" onClick={onRecheck} disabled={connecting}>{connecting ? '重试中…' : '重试连接'}</button>
        </p>}
        {health?.llm_provider === 'echo' && <p className="notice notice--warn">当前使用离线预设题目。
          <button type="button" className="button button--ghost button--small" onClick={onConfigureModel}>去系统配置</button>
        </p>}
      </div>
      <div className="console-grid">
        <section className="console-cell console-cell--materials" aria-labelledby="materials-heading">
          <header className="console-cell__head">
            <div className="console-cell__label"><span className="console-cell__number">01</span><div><small>SAVED MATERIALS</small><h2 id="materials-heading">选择面试材料</h2></div></div>
            <span className="console-chip">{Number(Boolean(resume)) + Number(Boolean(jd))} / 2 已选</span>
          </header>
          <div className="console-cell__body console-materials">
            <MaterialSelect kind="resume" selected={resume} onSelect={setResume} disabled={starting} onManage={() => onManageMaterials('resume')} />
            <MaterialSelect kind="jd" selected={jd} onSelect={setJd} disabled={starting} onManage={() => onManageMaterials('jd')} />
            <p className="console-footnote">在材料库上传与管理，此处只需选择。</p>
          </div>
        </section>

        <section className="console-cell console-cell--modes" aria-labelledby="format-heading">
          <header className="console-cell__head">
            <div className="console-cell__label"><span className="console-cell__number">02</span><div><small>INTERVIEW PROTOCOL</small><h2 id="format-heading">面试模式</h2></div></div>
            <span className="console-chip">{INTERVIEW_FORMAT_LABELS[interviewFormat]}</span>
          </header>
          <InterviewFormatSelect value={interviewFormat} bankId={bankId} disabled={starting}
            onChange={value => { setInterviewFormat(value); if (value === 'project') { setBankId(''); setBankTitle(''); } }}
            onBankChange={(id, title) => { setBankId(id); setBankTitle(title); }} onManage={onManageBanks} />
        </section>

        <section className="console-cell console-cell--scope" aria-labelledby="scope-heading">
          <header className="console-cell__head">
            <div className="console-cell__label"><span className="console-cell__number">03</span><div><small>PACE CONTROL</small><h2 id="scope-heading">面试节奏</h2></div></div>
            <span className="console-chip">{mode === 'by_time' ? '按时间' : '按题数'}</span>
          </header>
          <div className="console-cell__body console-pace">
            <ScopeCard mode={mode} durationMinutes={durationMinutes} questionLimit={questionLimit}
              disabled={starting} starting={starting} missing={missing} onModeChange={setMode}
              onDurationChange={setDurationMinutes} onQuestionLimitChange={setQuestionLimit}
              onStart={() => void handleStart()} showStartAction={false} />
            <p className="console-footnote">选择适合本次练习的节奏，结束后生成反馈。</p>
          </div>
        </section>

        <aside className="console-cell console-cell--summary" aria-label="本场面试">
          <header className="console-cell__head">
            <div className="console-cell__label"><span className="console-cell__number">04</span><div><small>READY CHECK</small><h2>本场面试</h2></div></div>
            <span className="console-chip">{readyCount} / 3 就绪</span>
          </header>
          <div className="console-cell__body console-ready">
            <div className="console-ready__meter" aria-label={`${readyCount} 项配置已就绪`}>
              {[Boolean(resume), Boolean(jd), true].map((ready, index) => <span key={index} className={ready ? 'is-ready' : ''} />)}
            </div>
            <dl className="console-ready__list">
              <div><dt><i className="is-ready" />面试模式</dt><dd>{INTERVIEW_FORMAT_LABELS[interviewFormat]}</dd></div>
              {interviewFormat !== 'project' && <div><dt><i className="is-ready" />八股来源</dt><dd title={bankTitle}>{bankTitle || '大模型生成'}</dd></div>}
              <div><dt><i className={resume ? 'is-ready' : ''} />简历</dt><dd title={resume?.title}>{resume?.title ?? '尚未选择'}</dd></div>
              <div><dt><i className={jd ? 'is-ready' : ''} />岗位 JD</dt><dd title={jd?.title}>{jd?.title ?? '尚未选择'}</dd></div>
              <div><dt><i className="is-ready" />面试节奏</dt><dd>{sessionSummary}</dd></div>
            </dl>
            {error && <p className="notice notice--error" role="alert">{error}</p>}
            <button type="button" className="button console-start" onClick={() => void handleStart()} disabled={starting || missing.length > 0 || offline}>
              <span>{starting ? '正在准备面试…' : '开始模拟面试'}</span><span aria-hidden="true">↗</span>
            </button>
            <p className="console-footnote">{offline ? '请先连接后端服务' : missing.length ? '选好简历和岗位，即可进入面试' : '配置已完成，准备进入面试'}</p>
          </div>
        </aside>
      </div>
    </div>
  );
}
