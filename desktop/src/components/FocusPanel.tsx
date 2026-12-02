/**
 * Left-hand focus panel.
 *
 * Spec §3.1: show the JD requirement and resume experience the current
 * question is targeting. The backend selects a requirement from the persisted
 * material analysis and checks resume quotations against the source text.
 */

import type { ReactElement } from 'react';
import type { MaterialMatch } from '../lib/api/types';

interface Props {
  jdPoint: string;
  resumePoint: string;
  materialMatch?: MaterialMatch | null;
  coveredIds?: string[];
}

export function FocusPanel({ jdPoint, resumePoint, materialMatch, coveredIds = [] }: Props): ReactElement | null {
  if (!jdPoint && !resumePoint && !materialMatch) return null;

  return (
    <aside className="focus">
      <h2 className="focus__title">本轮聚焦</h2>
      {jdPoint && (
        <div className="focus__block">
          <span className="focus__label">岗位要求</span>
          <p className="focus__text">{jdPoint}</p>
        </div>
      )}
      {resumePoint && (
        <div className="focus__block">
          <span className="focus__label">你的经历</span>
          <p className="focus__text">{resumePoint}</p>
        </div>
      )}
      {!resumePoint && jdPoint && <p className="focus__text">简历关联尚待验证，请结合真实经历作答。</p>}
      {materialMatch && (
        <details className="focus__matches">
          <summary>岗位匹配表（{materialMatch.requirements.length} 项）</summary>
          <p className="focus__text">
            {materialMatch.status === 'ready'
              ? '证据来自简历陈述，能力仍需面试验证。'
              : '语义匹配未完成，以下为待分析的岗位条目。'}
          </p>
          {materialMatch.warnings.map((warning) => <p className="focus__text" key={warning}>{warning}</p>)}
          {materialMatch.requirements.map((item) => (
            <section className="focus__block" key={item.id}>
              <strong>{item.competency} · {coveredIds.includes(item.id) ? '已提问' : '待提问'}</strong>
              <p className="focus__text">岗位：{item.jd_requirement}</p>
              <p className="focus__text">简历证据：{item.resume_evidence.join('；') || '尚无可核实的关联证据'}</p>
              <p className="focus__text">证据状态：{({ evidence_found: '存在相关陈述', partial_evidence: '证据不完整', no_evidence: '待核实' })[item.evidence_status]}</p>
              <p className="focus__text">待验证：{item.verification_points.join('；')}</p>
            </section>
          ))}
        </details>
      )}
    </aside>
  );
}
