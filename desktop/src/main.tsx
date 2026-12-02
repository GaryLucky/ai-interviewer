/**
 * Renderer entry point.
 *
 * Note the deliberate absence of `<StrictMode>`. In development it mounts,
 * unmounts and remounts every component, and the unmount runs
 * `useSpeechSynthesis`'s cleanup — which calls `speechSynthesis.cancel()`.
 * That cancels question 1's utterance before it is ever heard, so the very
 * first thing a developer sees is "the voice doesn't work". The guard that
 * prevents double-speaking also prevents the remount from re-issuing it.
 *
 * The tradeoff is losing StrictMode's effect-safety warnings; given this app
 * is largely effect-driven and audio has no way to be "rolled back", a broken
 * dev experience is the worse cost.
 */

import { createRoot } from 'react-dom/client';

import { App } from './App';
import './styles.css';

const container = document.getElementById('root');
if (!container) {
  throw new Error('找不到 #root 挂载点，index.html 可能被改动过。');
}

createRoot(container).render(<App />);
