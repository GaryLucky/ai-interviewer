import { useEffect, useState } from 'react';
import { api } from '../../lib/api/client';
import { INTERVIEW_FORMAT_LABELS, type InterviewFormat, type QuestionBankSummary } from '../../lib/api/types';

const DESCRIPTIONS = { project: '深挖项目经历、技术决策与个人贡献', technical: '匹配技术栈，考察基础原理与知识深度', pressure: '项目与八股交替，训练连续切换与应答' };

export function InterviewFormatSelect({ value, bankId, onChange, onBankChange, onManage, disabled }: {
  value: InterviewFormat; bankId: string; onChange: (mode: InterviewFormat) => void;
  onBankChange: (id: string, title: string) => void; onManage: () => void; disabled: boolean;
}) {
  return <div className="console-cell__body console-modes">
    <div className="interview-modes" role="group" aria-label="面试模式">
      {(['project', 'technical', 'pressure'] as InterviewFormat[]).map((mode, index) => (
        <button type="button" key={mode} aria-pressed={value === mode} disabled={disabled} className={`interview-mode${value === mode ? ' is-selected' : ''}`} onClick={() => onChange(mode)}>
          <span className="interview-mode__code">0{index + 1} / {['PROJECT', 'TECHNICAL', 'PRESSURE'][index]}</span>
          <strong>{INTERVIEW_FORMAT_LABELS[mode]}</strong><small>{DESCRIPTIONS[mode]}</small>
          <i aria-hidden="true">{value === mode ? '●' : '○'}</i>
        </button>
      ))}
    </div>
    {value !== 'project' ? <BankSelect id={bankId} disabled={disabled} onChange={onBankChange} onManage={onManage} />
      : <p className="console-mode-note">从真实项目出发，围绕岗位要求展开追问。</p>}
  </div>;
}

function BankSelect({ id, onChange, onManage, disabled }: { id: string; onChange: (id: string, title: string) => void; onManage: () => void; disabled: boolean }) {
  const [banks, setBanks] = useState<QuestionBankSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  useEffect(() => {
    let active = true;
    void api.listQuestionBanks().then(({ items }) => { if (active) setBanks(items); }).catch(() => {
      if (active) setError('八股集读取失败，可使用大模型生成，或重新进入此模式重试。');
    }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);
  return <div className="console-bank-select">
    <div className="material-select__head"><label className="field__label" htmlFor="question-bank">八股题库集（可选）</label>
      <button type="button" className="button button--ghost button--small" disabled={disabled} onClick={onManage}>管理八股集</button></div>
    <select id="question-bank" className="field__input" value={id} disabled={disabled || loading} onChange={(e) => onChange(e.target.value, banks.find(b => b.id === e.target.value)?.title || '')}>
      <option value="">{loading ? '正在读取八股集…' : '大模型生成 · 匹配简历与岗位 JD'}</option>
      {banks.map(bank => <option key={bank.id} value={bank.id} disabled={!bank.document_count}>{bank.title} · {bank.document_count} 份文档{!bank.document_count ? '（请先上传）' : ''}</option>)}
    </select>
    <p className="console-footnote">{error || (id ? '优先匹配题库知识点，无相关内容或已问完时由模型补充。' : '不选题库也能开始，面试官会结合简历与岗位生成技术题。')}</p>
  </div>;
}
