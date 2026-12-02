import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, expect, it, vi } from 'vitest';

import { HomePage } from './HomePage';
import { api } from '../lib/api/client';
import type { SpeechSynthesisApi } from '../features/interview/useSpeechSynthesis';
import type { HealthResponse, SessionView } from '../lib/api/types';

vi.mock('../lib/api/client', () => ({ ApiError: class extends Error {}, api: {
  listMaterials: vi.fn(), createSession: vi.fn(), getMaterial: vi.fn(),
  listQuestionBanks: vi.fn(),
} }));

const speech = { unlock: vi.fn(), prepare: vi.fn().mockResolvedValue(undefined) } as unknown as SpeechSynthesisApi;
const common = {
  health: { llm_provider: 'deepseek' } as HealthResponse, offline: false, connecting: false,
  onRecheck: vi.fn(), speech, onStarted: vi.fn(), onConfigureModel: vi.fn(),
  onManageMaterials: vi.fn(), onManageBanks: vi.fn(), recoverable: null, onResume: vi.fn(),
};

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(api.listQuestionBanks).mockResolvedValue({ items: [{ id: 'bank1', title: 'Python 八股', document_count: 2, character_count: 100, created_at: '' }] });
  vi.mocked(api.listMaterials).mockImplementation(async (kind) => ({
    items: [{ id: kind === 'resume' ? 'r1' : 'j1', kind, title: kind === 'resume' ? '后端版简历' : 'Python 岗位',
      source_filename: 'file.txt', character_count: 20, preview: '不应展示的原文内容', created_at: '', updated_at: '' }],
    has_more: false, next_offset: null,
  }));
});

it('offers selection only and starts an interview using material IDs', async () => {
  const session = { id: 's1', current_question: { text: '第一道题' } } as SessionView;
  vi.mocked(api.createSession).mockResolvedValue(session);
  const { container } = render(<HomePage {...common} />);
  expect(screen.queryByRole('img', { name: /模拟面试场景/ })).not.toBeInTheDocument();
  expect(screen.getByRole('group', { name: '面试模式' })).toBeInTheDocument();
  expect(screen.queryByLabelText('八股题库集（可选）')).not.toBeInTheDocument();
  expect(container.querySelector('input[type="file"]')).toBeNull();
  expect(screen.queryByRole('textbox')).not.toBeInTheDocument();
  expect(screen.queryByText('语音体验')).not.toBeInTheDocument();
  expect(screen.queryByText('不应展示的原文内容')).not.toBeInTheDocument();
  expect(screen.getByRole('button', { name: '开始模拟面试' })).toBeDisabled();
  await screen.findByRole('option', { name: '后端版简历' });
  fireEvent.change(screen.getByLabelText('简历'), { target: { value: 'r1' } });
  fireEvent.change(screen.getByLabelText('岗位 JD'), { target: { value: 'j1' } });
  fireEvent.click(screen.getByRole('button', { name: '开始模拟面试' }));
  await waitFor(() => expect(common.onStarted).toHaveBeenCalledWith(session));
  expect(api.createSession).toHaveBeenCalledWith({ resume_material_id: 'r1', jd_material_id: 'j1', mode: 'by_question_count', question_limit: 5, interview_format: 'project' });
  expect(api.getMaterial).not.toHaveBeenCalled();
});

it('selects a technical bank and clears it when returning to project interviews', async () => {
  render(<HomePage {...common} />);
  fireEvent.click(screen.getByRole('button', { name: /八股技术面/ }));
  await screen.findByRole('option', { name: 'Python 八股 · 2 份文档' });
  fireEvent.change(screen.getByLabelText('八股题库集（可选）'), { target: { value: 'bank1' } });
  fireEvent.change(screen.getByLabelText('简历'), { target: { value: 'r1' } });
  fireEvent.change(screen.getByLabelText('岗位 JD'), { target: { value: 'j1' } });
  vi.mocked(api.createSession).mockResolvedValue({ id: 'technical' } as SessionView);
  fireEvent.click(screen.getByRole('button', { name: '开始模拟面试' }));
  await waitFor(() => expect(api.createSession).toHaveBeenCalledWith(expect.objectContaining({ interview_format: 'technical', question_bank_id: 'bank1' })));
  await waitFor(() => expect(screen.getByRole('button', { name: '开始模拟面试' })).not.toBeDisabled());
  fireEvent.click(screen.getByRole('button', { name: /PROJECT.*项目面/ }));
  expect(screen.queryByLabelText('八股题库集（可选）')).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: '开始模拟面试' }));
  await waitFor(() => expect(api.createSession).toHaveBeenLastCalledWith(expect.objectContaining({ interview_format: 'project' })));
  expect(vi.mocked(api.createSession).mock.lastCall?.[0].question_bank_id).toBeUndefined();
});

it('routes material management to the independent library menus', async () => {
  render(<HomePage {...common} />);
  fireEvent.click(screen.getByRole('button', { name: '管理简历' }));
  expect(common.onManageMaterials).toHaveBeenCalledWith('resume');
  fireEvent.click(screen.getByRole('button', { name: '管理岗位 JD' }));
  expect(common.onManageMaterials).toHaveBeenCalledWith('jd');
  await screen.findByRole('option', { name: 'Python 岗位' });
});
