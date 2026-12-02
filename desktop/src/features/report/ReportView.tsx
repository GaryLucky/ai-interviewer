/**
 * End-of-interview feedback (spec §F4).
 *
 * The five sections are rendered in the spec's order. Two details matter:
 *
 * * A match point backed by no evidence is marked as such instead of being
 *   silently dropped or dressed up — the spec requires saying "无法判断"
 *   rather than inventing support.
 * * The Q&A review shows the user's confirmed text verbatim, so what they
 *   see here is exactly what they submitted, including their own edits.
 */

import type { ReactElement } from 'react';

import type { InterviewReport } from '../../lib/api/types';

interface Props {
  report: InterviewReport;
  onRestart: () => void;
  onDelete: () => void;
  onCancelDelete: () => void;
  deleteArmed: boolean;
  deleting: boolean;
}

export function ReportView({
  report,
  onRestart,
  onDelete,
  onCancelDelete,
  deleteArmed,
  deleting,
}: Props): ReactElement {
  return (
    <div className="report">
      <header className="report__head">
        <h1 className="report__title">面试反馈</h1>
        <div className="report__actions">
          {deleteArmed && (
            <button type="button" className="button button--ghost button--small" disabled={deleting} onClick={onCancelDelete}>
              取消
            </button>
          )}
          <button
            type="button"
            className={`button ${deleteArmed ? 'button--danger' : 'button--ghost-danger'}`}
            disabled={deleting}
            title="同时永久删除本次面试的题目和回答"
            onClick={onDelete}
          >
            {deleting ? '删除中…' : deleteArmed ? '确认永久删除' : '删除报告'}
          </button>
          <button type="button" className="button button--ghost" disabled={deleting} onClick={onRestart}>
            重新开始
          </button>
        </div>
      </header>

      {report.insufficient_material ? (
        <p className="notice notice--warn">{report.insufficient_reason}</p>
      ) : null}

      <Section title="岗位匹配点" count={report.job_match_points.length}>
        {report.job_match_points.map((point, index) => (
          <article
            className={`card${point.source === 'insufficient' ? ' card--muted' : ''}`}
            key={index}
          >
            <h3 className="card__title">{point.jd_requirement}</h3>
            <p className="card__body">{point.evidence}</p>
            <span className="card__tag">
              {point.source === 'resume'
                ? '依据：简历'
                : point.source === 'answer'
                  ? '依据：回答'
                  : '依据不足'}
            </span>
          </article>
        ))}
      </Section>

      <Section title="回答亮点" count={report.answer_highlights.length}>
        {report.answer_highlights.map((item, index) => (
          <article className="card" key={index}>
            <h3 className="card__title">{item.question}</h3>
            <p className="card__body">{item.highlight}</p>
          </article>
        ))}
      </Section>

      <Section title="待改进点" count={report.improvements.length}>
        {report.improvements.map((item, index) => (
          <article className="card card--warn" key={index}>
            <h3 className="card__title">{item.issue}</h3>
            <p className="card__body">{item.suggestion}</p>
          </article>
        ))}
      </Section>

      <Section title="行动建议" count={report.action_items.length}>
        <ul className="tips">
          {report.action_items.map((item, index) => (
            <li key={index}>{item}</li>
          ))}
        </ul>
      </Section>

      <Section title="问答回顾" count={report.qa_review.length}>
        {report.qa_review.map((item) => (
          <article className="card card--qa" key={item.index}>
            <h3 className="card__title">
              <span className="card__index">第 {item.index} 题</span>
              {item.is_followup && <span className="card__tag">追问</span>}
            </h3>
            <p className="card__question">{item.question}</p>
            <p className="card__answer">{item.answer}</p>
          </article>
        ))}
      </Section>

      <footer className="report__foot">
        由 {report.model} 生成
        {report.cached ? '（已缓存）' : ''}
      </footer>
    </div>
  );
}

interface SectionProps {
  title: string;
  count: number;
  children: React.ReactNode;
}

function Section({ title, count, children }: SectionProps): ReactElement | null {
  if (count === 0) return null;
  return (
    <section className="report__section">
      <h2 className="report__section-title">
        {title}
        <span className="report__count">{count}</span>
      </h2>
      {children}
    </section>
  );
}
