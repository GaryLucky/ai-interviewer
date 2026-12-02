import { fireEvent, render, screen } from '@testing-library/react';
import { expect, it, vi } from 'vitest';

import { StatusBar } from './StatusBar';

it('keeps the mute control available during an interview', () => {
  const toggle = vi.fn();
  const props = { roleLabel: '模拟面试', mode: 'by_question_count' as const, questionCount: 1, questionLimit: 5,
    secondsRemaining: null, shouldWarnTime: false, onToggleMute: toggle, onEnd: vi.fn(), ending: false };
  const { rerender } = render(<StatusBar {...props} muted={false} />);
  fireEvent.click(screen.getByTitle('静音'));
  expect(toggle).toHaveBeenCalledOnce();
  rerender(<StatusBar {...props} muted />);
  expect(screen.getByTitle('取消静音')).toHaveAttribute('aria-pressed', 'true');
});
