/**
 * Report page (spec §3 step 8).
 *
 * Generation is a separate, retryable step — the report endpoint is
 * idempotent, so retrying after a failure returns the same report rather than
 * producing a second, different one.
 */

import { useCallback, useEffect, useState, type ReactElement } from 'react';

import { ReportView } from '../features/report/ReportView';
import { ApiError, api } from '../lib/api/client';
import type { InterviewReport } from '../lib/api/types';

interface Props {
  sessionId: string;
  onRestart: () => void;
  onDeleted: () => void;
}

export function ReportPage({ sessionId, onRestart, onDeleted }: Props): ReactElement {
  const [report, setReport] = useState<InterviewReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [deleteArmed, setDeleteArmed] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const load = useCallback(async (): Promise<void> => {
    setLoading(true);
    setError(null);
    try {
      setReport(await api.getReport(sessionId));
    } catch (cause) {
      setError(
        cause instanceof ApiError ? cause.message : '生成反馈失败，请重试。',
      );
    } finally {
      setLoading(false);
    }
  }, [sessionId]);

  useEffect(() => {
    void load();
  }, [load]);

  const remove = async (): Promise<void> => {
    if (!deleteArmed) {
      setDeleteArmed(true);
      return;
    }
    setDeleting(true);
    setDeleteError(null);
    try {
      await api.deleteReport(sessionId);
      onDeleted();
    } catch (cause) {
      setDeleteError(cause instanceof ApiError ? cause.message : '删除面试报告失败。');
      setDeleting(false);
      setDeleteArmed(false);
    }
  };

  if (loading) {
    return (
      <div className="page page--centered">
        <p className="loading">正在根据本次面试生成反馈…</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="page page--centered">
        <p className="notice notice--error">{error}</p>
        <div className="page__actions">
          <button type="button" className="button button--ghost" onClick={onRestart}>
            重新开始
          </button>
          <button type="button" className="button button--primary" onClick={() => void load()}>
            重试生成反馈
          </button>
        </div>
      </div>
    );
  }

  if (!report) return <div className="page page--centered" />;

  return (
    <div className="page page--report">
      {deleteError && <p className="notice notice--error">{deleteError}</p>}
      <ReportView
        report={report}
        onRestart={onRestart}
        onDelete={() => void remove()}
        onCancelDelete={() => setDeleteArmed(false)}
        deleteArmed={deleteArmed}
        deleting={deleting}
      />
    </div>
  );
}
