import { fireEvent, render, screen } from '@testing-library/react';
import { beforeEach, expect, it, vi } from 'vitest';

import { App } from './App';
import { api } from './lib/api/client';

vi.mock('./lib/useHealth', () => ({ useHealth: () => ({ health: null, offline: false, connecting: false, recheck: vi.fn() }) }));
vi.mock('./features/interview/useSpeechSynthesis', () => ({ useSpeechSynthesis: () => ({ unlock: vi.fn(), prepare: vi.fn() }) }));
vi.mock('./lib/api/client', () => ({ ApiError: class extends Error {}, api: {
  listMaterials: vi.fn().mockResolvedValue({ items: [], has_more: false, next_offset: null }),
  listQuestionBanks: vi.fn().mockResolvedValue({ items: [] }),
  getModelConfig: vi.fn().mockResolvedValue({}), getVoiceConfig: vi.fn().mockResolvedValue({}), getStorageConfig: vi.fn().mockResolvedValue({}),
} }));

beforeEach(() => {
  vi.mocked(api.listQuestionBanks).mockResolvedValue({ items: [] });
  vi.mocked(api.listMaterials).mockResolvedValue({ items: [], has_more: false, next_offset: null });
  vi.mocked(api.getModelConfig).mockResolvedValue({} as never);
  vi.mocked(api.getVoiceConfig).mockResolvedValue({} as never);
  vi.mocked(api.getStorageConfig).mockResolvedValue({} as never);
});

it('navigates to separate libraries and opens system settings directly on its controls', async () => {
  render(<App />);
  fireEvent.click(screen.getByRole('button', { name: '简历库' }));
  await screen.findByRole('heading', { name: '简历库' });
  expect(screen.getByRole('button', { name: '选择简历文件' })).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: '岗位 JD 库' }));
  await screen.findByRole('heading', { name: '岗位 JD 库' });
  expect(screen.getByRole('button', { name: '选择岗位 JD 文件' })).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: '八股集配置' }));
  await screen.findByRole('heading', { name: '八股集' });
  expect(screen.getByRole('button', { name: '新建八股集' })).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: '系统配置' }));
  expect(screen.getByRole('tab', { name: '后端连接' })).toBeInTheDocument();
  expect(screen.queryByRole('heading', { name: '系统配置' })).not.toBeInTheDocument();
  expect(screen.queryByText('SYSTEM SETTINGS / 系统控制台')).not.toBeInTheDocument();
  expect(screen.queryByText('LOCAL SETTINGS')).not.toBeInTheDocument();
});
