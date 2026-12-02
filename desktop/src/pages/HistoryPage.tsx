import { useCallback, useEffect, useState, type ReactElement } from 'react';

import { ApiError, api } from '../lib/api/client';
import type {
  SessionHistoryItem,
  SessionView,
} from '../lib/api/types';

interface Props {
  storage: 'sqlite' | 'postgres' | null;
  onBeforeResume: () => void;
  onResume: (session: SessionView) => void;
  onOpenReport: (session: SessionView) => void;
}

function formatDate(value: string): string {
  return new Intl.DateTimeFormat('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  }).format(new Date(value));
}

function statusLabel(item: SessionHistoryItem): string {
  if (item.status === 'finished') return item.has_report ? '报告已生成' : '待生成报告';
  if (item.status === 'created') return '待开始';
  if (item.status === 'expiring') return '请完成当前回答';
  return '进行中';
}

export function HistoryPage({ storage, onBeforeResume, onResume, onOpenReport }: Props): ReactElement {
  const [items, setItems] = useState<SessionHistoryItem[]>([]);
  const [nextOffset, setNextOffset] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [openingId, setOpeningId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [confirmingId, setConfirmingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async (offset = 0): Promise<void> => {
    offset === 0 ? setLoading(true) : setLoadingMore(true);
    setError(null);
    try {
      const page = await api.listSessions(30, offset);
      setItems((current) => (offset === 0 ? page.items : [...current, ...page.items]));
      setNextOffset(page.next_offset);
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : '加载面试历史失败。');
    } finally {
      setLoading(false);
      setLoadingMore(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const open = async (item: SessionHistoryItem): Promise<void> => {
    if (item.status !== 'finished') onBeforeResume();
    setOpeningId(item.id);
    setError(null);
    try {
      const session = await api.getSession(item.id);
      if (session.status === 'finished') onOpenReport(session);
      else onResume(session);
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : '打开面试失败。');
      await load();
    } finally {
      setOpeningId(null);
    }
  };

  const removeReport = async (item: SessionHistoryItem): Promise<void> => {
    if (confirmingId !== item.id) {
      setConfirmingId(item.id);
      return;
    }
    setDeletingId(item.id);
    setError(null);
    try {
      await api.deleteReport(item.id);
      setItems((current) => current.filter((candidate) => candidate.id !== item.id));
      setConfirmingId(null);
      // Reset pagination after a row disappears; otherwise the old offset
      // would skip one record when the user next clicks "加载更多".
      await load();
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : '删除面试报告失败。');
    } finally {
      setDeletingId(null);
    }
  };

  return (
    <div className="page history-page">
      <header className="history-head">
        <div>
          <p className="console-head__overline">INTERVIEW ARCHIVE / 面试档案</p>
          <h1 className="history-head__title">继续上次练习，或回看面试报告。</h1>
          <p>未完成的面试会保留题目和已提交回答，继续时不会从头开始。</p>
        </div>
        <button type="button" className="button button--ghost" onClick={() => void load()} disabled={loading}>
          刷新
        </button>
      </header>

      {storage === 'sqlite' && <p className="notice notice--ok">历史记录已保存在本地 SQLite 数据库。</p>}
      {error && <p className="notice notice--error">{error}</p>}

      {loading ? (
        <p className="loading">正在读取面试历史…</p>
      ) : items.length === 0 ? (
        <div className="history-empty">
          <strong>还没有面试记录</strong>
          <span>完成或退出一场面试后，它会出现在这里。</span>
        </div>
      ) : (
        <div className="history-list">
          {items.map((item) => {
            const finished = item.status === 'finished';
            const target = item.question_limit ?? item.duration_minutes;
            const unit = item.question_limit !== null ? '题' : '分钟';
            return (
              <article className="history-card" key={item.id}>
                <div className="history-card__main">
                  <div className="history-card__topline">
                    <span className={`history-status history-status--${finished ? 'finished' : 'active'}`}>
                      {statusLabel(item)}
                    </span>
                    <time>{formatDate(item.created_at)}</time>
                  </div>
                  <h2>{item.jd_preview || '未命名岗位'}</h2>
                  <p>
                    已回答 {item.answered_count} / 已出 {item.question_count} 题
                    <span>·</span>设定 {target} {unit}
                  </p>
                </div>
                <div className="history-card__actions">
                  {finished && confirmingId === item.id && (
                    <button
                      type="button"
                      className="button button--ghost button--small"
                      disabled={deletingId !== null}
                      onClick={() => setConfirmingId(null)}
                    >
                      取消
                    </button>
                  )}
                  {finished && (
                    <button
                      type="button"
                      className={`button button--small ${confirmingId === item.id ? 'button--danger' : 'button--ghost-danger'}`}
                      disabled={openingId !== null || deletingId !== null}
                      title="同时永久删除本次面试的题目和回答"
                      onClick={() => void removeReport(item)}
                    >
                      {deletingId === item.id
                        ? '删除中…'
                        : confirmingId === item.id
                          ? '确认永久删除'
                          : '删除报告'}
                    </button>
                  )}
                  <button
                    type="button"
                    className={`button ${finished ? 'button--ghost' : 'button--primary'}`}
                    disabled={openingId !== null || deletingId !== null}
                    onClick={() => void open(item)}
                  >
                    {openingId === item.id
                      ? '打开中…'
                      : finished
                        ? item.has_report ? '查看报告' : '生成报告'
                        : '继续面试'}
                  </button>
                </div>
              </article>
            );
          })}
        </div>
      )}

      {nextOffset !== null && (
        <button type="button" className="button button--ghost history-more" disabled={loadingMore} onClick={() => void load(nextOffset)}>
          {loadingMore ? '加载中…' : '加载更多'}
        </button>
      )}
    </div>
  );
}
