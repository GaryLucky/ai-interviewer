import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, expect, it, vi } from 'vitest';
import { QuestionBanksPage } from './QuestionBanksPage';
import { api } from '../lib/api/client';

vi.mock('../lib/api/client', () => ({ api: {
  listQuestionBanks: vi.fn(), getQuestionBank: vi.fn(), createQuestionBank: vi.fn(), renameQuestionBank: vi.fn(),
  deleteQuestionBank: vi.fn(), uploadBankDocument: vi.fn(), deleteBankDocument: vi.fn(),
} }));
const bank = { id:'b1', title:'Java 后端', document_count:1, character_count:30, created_at:'' };
const detail = { ...bank, documents:[{ id:'d1', filename:'JVM.md', character_count:30, created_at:'' }] };
beforeEach(() => {
  vi.resetAllMocks();
  vi.mocked(api.listQuestionBanks).mockResolvedValue({ items:[bank] });
  vi.mocked(api.getQuestionBank).mockResolvedValue(detail);
});

it('adds multiple documents and reports individual failures', async () => {
  vi.mocked(api.uploadBankDocument).mockResolvedValueOnce({ id:'d2', filename:'redis.txt', warnings:[] }).mockRejectedValueOnce(new Error('文件损坏'));
  render(<QuestionBanksPage offline={false} />);
  await screen.findByText('JVM.md');
  fireEvent.change(screen.getByLabelText('上传八股文档'), { target:{ files:[new File(['Redis'],'redis.txt'),new File(['bad'],'bad.pdf')] } });
  await screen.findByText('已添加 1 份八股文档。');
  expect(screen.getByRole('alert')).toHaveTextContent('bad.pdf：文件损坏');
  expect(api.uploadBankDocument).toHaveBeenCalledTimes(2);
  expect(api.uploadBankDocument).toHaveBeenCalledWith('b1',expect.any(File));
});

it('creates named collections and requires confirmation before deleting documents', async () => {
  vi.mocked(api.createQuestionBank).mockResolvedValue(bank);
  vi.mocked(api.deleteBankDocument).mockResolvedValue(undefined);
  render(<QuestionBanksPage offline={false} />);
  fireEvent.change(screen.getByLabelText('新八股集名称'),{ target:{ value:'Java 后端' } });
  fireEvent.click(screen.getByRole('button',{ name:'新建八股集' }));
  await waitFor(() => expect(api.createQuestionBank).toHaveBeenCalledWith('Java 后端'));
  await screen.findByText('JVM.md');
  await waitFor(() => expect(screen.getByRole('button',{ name:'删除文档' })).not.toBeDisabled());
  fireEvent.click(screen.getByRole('button',{ name:'删除文档' }));
  expect(api.deleteBankDocument).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button',{ name:'确认删除文档' }));
  await waitFor(() => expect(api.deleteBankDocument).toHaveBeenCalledWith('b1','d1'));
});
