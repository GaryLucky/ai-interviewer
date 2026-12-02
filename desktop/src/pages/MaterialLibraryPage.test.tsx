import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';

import { MaterialLibraryPage } from './MaterialLibraryPage';
import { api } from '../lib/api/client';

vi.mock('../lib/api/client', () => ({ api: {
  listMaterials: vi.fn(), uploadMaterial: vi.fn(), renameMaterial: vi.fn(), deleteMaterial: vi.fn(),
  getMaterial: vi.fn(), getMaterialSource: vi.fn(),
} }));
const material = { id: 'r1', kind: 'resume' as const, title: '后端版简历', text: '不会展示的简历正文',
  source_filename: 'backend.txt', created_at: '2026-10-25', updated_at: '2026-10-25' };

beforeEach(() => {
  vi.resetAllMocks();
  Object.defineProperty(HTMLDialogElement.prototype, 'showModal', { configurable: true, value: function (this: HTMLDialogElement) { this.setAttribute('open', ''); } });
  vi.mocked(api.listMaterials).mockResolvedValue({ items: [{ ...material, character_count: 20, preview: material.text }], has_more: false, next_offset: null });
});

afterEach(() => vi.unstubAllGlobals());

it('uploads multiple files independently without showing inline content or editors', async () => {
  vi.mocked(api.uploadMaterial).mockResolvedValueOnce({ material, warnings: [] }).mockRejectedValueOnce(new Error('文件损坏'));
  render(<MaterialLibraryPage kind="resume" offline={false} onConfigureInterview={vi.fn()} />);
  await screen.findByRole('heading', { name: '后端版简历' });
  expect(screen.queryByText(material.text)).not.toBeInTheDocument();
  expect(screen.queryByRole('textbox')).not.toBeInTheDocument();
  fireEvent.change(screen.getByLabelText('上传简历文件'), { target: { files: [new File(['a'], 'backend.txt'), new File(['bad'], 'broken.pdf')] } });
  await screen.findByText('已保存 1 份简历。');
  expect(screen.getByRole('alert')).toHaveTextContent('broken.pdf：文件损坏');
  expect(api.uploadMaterial).toHaveBeenCalledTimes(2);
});

it('previews original PDF and releases its object URL when closed', async () => {
  const create = vi.fn(() => 'blob:resume-preview');
  const revoke = vi.fn();
  vi.stubGlobal('URL', { createObjectURL: create, revokeObjectURL: revoke });
  vi.mocked(api.getMaterial).mockResolvedValue({ ...material, source_filename: 'resume.pdf', has_source_file: true });
  vi.mocked(api.getMaterialSource).mockResolvedValue(new Blob(['%PDF-original'], { type: 'application/pdf' }));
  render(<MaterialLibraryPage kind="resume" offline={false} onConfigureInterview={vi.fn()} />);
  fireEvent.click(await screen.findByRole('button', { name: '查看简历' }));
  const preview = await screen.findByTitle('简历原始 PDF');
  expect(preview).toHaveAttribute('src', 'blob:resume-preview');
  expect(api.getMaterialSource).toHaveBeenCalledWith('r1');
  fireEvent.click(screen.getByRole('button', { name: '查看识别文字' }));
  expect(screen.getByLabelText('简历识别文字')).toHaveTextContent(material.text);
  fireEvent.click(screen.getByRole('button', { name: '关闭预览' }));
  expect(revoke).toHaveBeenCalledWith('blob:resume-preview');
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
});

it('shows read-only text for old uploads without an original', async () => {
  vi.mocked(api.getMaterial).mockResolvedValue(material);
  render(<MaterialLibraryPage kind="resume" offline={false} onConfigureInterview={vi.fn()} />);
  fireEvent.click(await screen.findByRole('button', { name: '查看简历' }));
  await waitFor(() => expect(screen.getByLabelText('简历识别文字')).toHaveTextContent(material.text));
  expect(screen.getByText(/上传时未保留原文件/)).toBeInTheDocument();
  expect(api.getMaterialSource).not.toHaveBeenCalled();
  expect(screen.queryByRole('textbox')).not.toBeInTheDocument();
});

it('allows deleting an entry after confirmation', async () => {
  vi.mocked(api.deleteMaterial).mockResolvedValue(undefined);
  render(<MaterialLibraryPage kind="resume" offline={false} onConfigureInterview={vi.fn()} />);
  await screen.findByRole('heading', { name: '后端版简历' });
  fireEvent.click(screen.getByRole('button', { name: '删除' }));
  expect(api.deleteMaterial).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button', { name: '确认删除' }));
  await screen.findByText('已删除，历史面试不受影响。');
  expect(api.deleteMaterial).toHaveBeenCalledWith('r1');
});
