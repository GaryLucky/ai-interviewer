/**
 * Sidebar shell around the non-immersive pages.
 *
 * Deliberately *not* used by the interview page. That screen is a full-bleed
 * visual-novel stage, and spec §3.1 asks for the visual focus to stay on the
 * character and the dialogue; a persistent nav rail would both crowd the
 * artwork and invite the user to click away mid-answer.
 */

import type { ReactElement, ReactNode } from 'react';

import { TitleBar } from './TitleBar';

export type ShellPage = 'home' | 'resumes' | 'jobs' | 'banks' | 'history' | 'config';

interface NavItem {
  id: ShellPage;
  label: string;
  icon: ReactElement;
}

const NAV: NavItem[] = [
  {
    id: 'home',
    label: '面试配置台',
    icon: (
      <svg viewBox="0 0 16 16" aria-hidden="true">
        <path d="M8 1.5 14.5 8 8 14.5 1.5 8z" stroke="currentColor" strokeWidth="1.2" fill="none" />
      </svg>
    ),
  },
  {
    id: 'resumes',
    label: '简历库',
    icon: <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3 1.5h7l3 3v10H3zM6 7h4M6 10h4" stroke="currentColor" strokeWidth="1.2" fill="none" /></svg>,
  },
  {
    id: 'jobs',
    label: '岗位 JD 库',
    icon: <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M2 5h12v8.5H2zM5.5 5V2.5h5V5M2 8h12" stroke="currentColor" strokeWidth="1.2" fill="none" /></svg>,
  },
  {
    id: 'banks',
    label: '八股集配置',
    icon: <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M2 3h5l1 2h6v9H2zM5 8h6M5 11h4" stroke="currentColor" strokeWidth="1.2" fill="none" /></svg>,
  },
  {
    id: 'history',
    label: '面试历史',
    icon: (
      <svg viewBox="0 0 16 16" aria-hidden="true">
        <path d="M3 2.5h10v11H3zM5.5 5h5M5.5 8h5M5.5 11h3" stroke="currentColor" strokeWidth="1.2" fill="none" />
      </svg>
    ),
  },
  {
    id: 'config',
    label: '系统配置',
    icon: (
      <svg viewBox="0 0 16 16" aria-hidden="true">
        <circle cx="8" cy="8" r="2.4" stroke="currentColor" strokeWidth="1.2" fill="none" />
        <path
          d="M8 1.8v2M8 12.2v2M1.8 8h2M12.2 8h2M3.6 3.6l1.4 1.4M11 11l1.4 1.4M12.4 3.6 11 5M5 11l-1.4 1.4"
          stroke="currentColor"
          strokeWidth="1.2"
        />
      </svg>
    ),
  },
];

interface Props {
  page: ShellPage;
  onNavigate: (page: ShellPage) => void;
  /** Rendered under the title bar. */
  children: ReactNode;
}

export function AppShell({ page, onNavigate, children }: Props): ReactElement {
  const current = NAV.find((item) => item.id === page);

  return (
    <div className="shell">
      <TitleBar label={current?.label ?? ''} />

      <div className="shell__body">
        <nav className="sidebar" aria-label="主导航">
          <div className="sidebar__brand">
            <span className="sidebar__wordmark">MIRROR</span>
            <span className="sidebar__tagline">AI MOCK INTERVIEW</span>
          </div>

          <p className="sidebar__section">WORKSPACE / 工作台</p>

          <ul className="sidebar__nav">
            {NAV.map((item) => (
              <li key={item.id}>
                <button
                  type="button"
                  className={`sidebar__item${page === item.id ? ' sidebar__item--active' : ''}`}
                  onClick={() => onNavigate(item.id)}
                  aria-current={page === item.id ? 'page' : undefined}
                >
                  <span className="sidebar__icon">{item.icon}</span>
                  {item.label}
                </button>
              </li>
            ))}
          </ul>

          <div className="sidebar__note">
            <span className="sidebar__note-dot" aria-hidden="true" />
            <strong>准备面试</strong>
            <p>先在材料库上传简历和岗位，再到配置台选择并开始。</p>
          </div>
        </nav>

        <main className="shell__content">{children}</main>
      </div>
    </div>
  );
}
