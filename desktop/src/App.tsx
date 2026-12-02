/**
 * App shell and page switching.
 *
 * Navigation is component state, never a URL change. That is not just a
 * style choice: Chromium's speech-autoplay activation is granted per document
 * realm, so a full page load between the home screen and the interview would
 * silently strip the ability to read question 1 aloud. It also matches the
 * spec's requirement that recording, transcribing and waiting are state
 * changes on one page rather than navigations.
 *
 * `useSpeechSynthesis` is owned here, above the pages, so mute state and the
 * granted activation outlive any single page.
 *
 * The interview page is deliberately *outside* `AppShell`: it is a full-bleed
 * visual-novel stage, and a persistent nav rail would crowd the artwork and
 * invite the user to click away mid-answer (spec §3.1).
 */

import { useCallback, useEffect, useState, type ReactElement } from 'react';

import { AppShell, type ShellPage } from './components/AppShell';
import { useSpeechSynthesis } from './features/interview/useSpeechSynthesis';
import { api } from './lib/api/client';
import type { SessionHistoryItem, SessionView } from './lib/api/types';
import { useHealth } from './lib/useHealth';
import { HomePage } from './pages/HomePage';
import { HistoryPage } from './pages/HistoryPage';
import { InterviewPage } from './pages/InterviewPage';
import { ModelConfigPage } from './pages/ModelConfigPage';
import { ReportPage } from './pages/ReportPage';
import { MaterialLibraryPage } from './pages/MaterialLibraryPage';
import { QuestionBanksPage } from './pages/QuestionBanksPage';

/** `interview` is the one page rendered outside the shell. */
type Page = ShellPage | 'interview' | 'report';

export function App(): ReactElement {
  const { health, offline, connecting, recheck } = useHealth();
  const speech = useSpeechSynthesis(health?.tts_provider);
  const [page, setPage] = useState<Page>('home');
  const [session, setSession] = useState<SessionView | null>(null);
  const [recoverable, setRecoverable] = useState<SessionHistoryItem | null>(null);

  useEffect(() => {
    if (!health || offline) return;
    let cancelled = false;
    void api.listSessions(100).then((result) => {
      if (!cancelled) {
        setRecoverable(result.items.find((item) => item.status !== 'finished') ?? null);
      }
    }).catch(() => undefined);
    return () => { cancelled = true; };
  }, [health, offline, page]);

  const handleStarted = useCallback((next: SessionView) => {
    setSession(next);
    setRecoverable(null);
    setPage('interview');
  }, []);

  const handleFinished = useCallback(() => {
    setPage('report');
  }, []);

  const handleRestart = useCallback(() => {
    setSession(null);
    setPage('home');
  }, []);

  const handleResume = useCallback((next: SessionView) => {
    setSession(next);
    setRecoverable(null);
    setPage('interview');
  }, []);

  const handleResumeLatest = useCallback(async () => {
    if (!recoverable) return;
    speech.unlock();
    try {
      const next = await api.getSession(recoverable.id);
      await speech.prepare(next.current_question?.text ?? '');
      handleResume(next);
    } catch {
      setRecoverable(null);
      setPage('history');
    }
  }, [recoverable, speech, handleResume]);

  const handleOpenReport = useCallback((next: SessionView) => {
    setSession(next);
    setPage('report');
  }, []);

  const handleReportDeleted = useCallback(() => {
    setSession(null);
    setPage('history');
  }, []);

  // The interview stage owns the whole window: no sidebar, no title bar.
  if (page === 'interview' && session) {
    return (
      <InterviewPage
        // Remount for a new session so per-question refs start clean.
        key={session.id}
        initialSession={session}
        speech={speech}
        onFinished={handleFinished}
        onRestart={handleRestart}
      />
    );
  }

  // The report screen borrows the home navigation highlight.
  // 'interview' is included because the guard above is `page === 'interview'
  // && session`, so TypeScript cannot rule it out here — and if it ever were
  // reached without a session, home is the sane thing to show.
  const shellPage: ShellPage =
    page === 'report' || page === 'interview' ? 'home' : page;

  return (
    <AppShell page={shellPage} onNavigate={setPage}>
      {page === 'home' && (
        <HomePage
          health={health}
          offline={offline}
          connecting={connecting}
          onRecheck={recheck}
          speech={speech}
          onStarted={handleStarted}
          onConfigureModel={() => setPage('config')}
          onManageMaterials={(kind) => setPage(kind === 'resume' ? 'resumes' : 'jobs')}
          onManageBanks={() => setPage('banks')}
          recoverable={recoverable}
          onResume={() => void handleResumeLatest()}
        />
      )}

      {page === 'history' && (
        <HistoryPage
          storage={health?.session_storage ?? null}
          onBeforeResume={speech.unlock}
          onResume={handleResume}
          onOpenReport={handleOpenReport}
        />
      )}

      {page === 'config' && <ModelConfigPage onHealthRefresh={recheck} />}
      {page === 'banks' && <QuestionBanksPage offline={offline} />}

      {(page === 'resumes' || page === 'jobs') && (
        <MaterialLibraryPage key={page} kind={page === 'resumes' ? 'resume' : 'jd'} offline={offline}
          onConfigureInterview={() => setPage('home')} />
      )}

      {page === 'report' && session && (
        <ReportPage
          sessionId={session.id}
          onRestart={handleRestart}
          onDeleted={handleReportDeleted}
        />
      )}
    </AppShell>
  );
}
