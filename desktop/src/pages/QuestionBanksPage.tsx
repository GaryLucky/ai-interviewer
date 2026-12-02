import { useEffect, useRef, useState } from 'react';
import { api } from '../lib/api/client';
import type { QuestionBankSummary, QuestionBankDetail } from '../lib/api/types';

export function QuestionBanksPage({ offline }: { offline: boolean }) {
  const [banks, setBanks] = useState<QuestionBankSummary[]>([]);
  const [selected, setSelected] = useState('');
  const [detail, setDetail] = useState<QuestionBankDetail | null>(null);
  const [title, setTitle] = useState('');
  const [rename, setRename] = useState('');
  const [renaming, setRenaming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [confirm, setConfirm] = useState('');
  const picker = useRef<HTMLInputElement>(null);
  const generation = useRef(0);

  const refresh = async () => { const page = await api.listQuestionBanks(); setBanks(page.items); return page.items; };
  useEffect(() => {
    let active = true;
    void api.listQuestionBanks().then(page => { if (active) { setBanks(page.items); setSelected(page.items[0]?.id || ''); } }).catch(cause => {
      if (active) setError(cause instanceof Error ? cause.message : '八股集读取失败。');
    }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);
  useEffect(() => {
    const current = ++generation.current; setDetail(null); setRenaming(false); setConfirm('');
    if (!selected) return;
    void api.getQuestionBank(selected).then(bank => { if (current === generation.current) { setDetail(bank); setRename(bank.title); } }).catch(cause => {
      if (current === generation.current) setError(cause instanceof Error ? cause.message : '八股集读取失败。');
    });
    return () => { generation.current++; };
  }, [selected]);

  const act = async (operation: () => Promise<void>) => {
    setBusy(true); setError(''); setNotice('');
    try { await operation(); } catch (cause) { setError(cause instanceof Error ? cause.message : '操作失败，请重试。'); }
    finally { setBusy(false); }
  };
  const upload = async (files: File[]) => {
    if (!selected || !files.length) return;
    await act(async () => {
      let saved = 0; const failures: string[] = [];
      for (const [index, file] of files.entries()) {
        setNotice(`正在处理 ${index + 1}/${files.length}：${file.name}`);
        try { const result = await api.uploadBankDocument(selected, file); saved++; failures.push(...result.warnings.map(w => `${file.name}：${w}`)); }
        catch (cause) { failures.push(`${file.name}：${cause instanceof Error ? cause.message : '上传失败'}`); }
      }
      setNotice(`已添加 ${saved} 份八股文档。`); setError(failures.join('；'));
      setDetail(await api.getQuestionBank(selected)); await refresh();
    });
  };
  return <div className="page library-page banks-page">
    <header className="library-head"><div><p className="console-head__overline">KNOWLEDGE VAULT / 八股集配置</p><h1>八股集</h1><p className="console-head__subtitle">按技术方向整理题库，一个八股集可以包含多份文档。</p></div><span className="console-chip">{banks.length} 个题集</span></header>
    <form className="bank-create" onSubmit={e => { e.preventDefault(); void act(async () => { const bank = await api.createQuestionBank(title.trim()); await refresh(); setSelected(bank.id); setTitle(''); }); }}>
      <input className="field__input" aria-label="新八股集名称" placeholder="例如：Java 后端 / AI 应用开发" value={title} maxLength={120} onChange={e => setTitle(e.target.value)} disabled={busy || offline} />
      <button className="button button--primary" disabled={!title.trim() || busy || offline}>新建八股集</button>
    </form>
    {offline && <p className="notice notice--error">后端未连接，请连接后管理题集。</p>}
    {error && <p className="notice notice--error" role="alert">{error}</p>}{notice && <p className="notice notice--ok" role="status">{notice}</p>}
    {loading ? <p>正在读取八股集…</p> : <div className="bank-workspace">
      <aside className="bank-catalog" aria-label="八股集列表">{banks.map(bank => <button type="button" className={`bank-card${selected === bank.id ? ' is-selected' : ''}`} key={bank.id} disabled={busy} aria-pressed={selected === bank.id} onClick={() => setSelected(bank.id)}><strong>{bank.title}</strong><span>{bank.document_count} 份文档 · {bank.character_count.toLocaleString()} 字</span></button>)}
        {!banks.length && <p className="field__hint">先新建一个八股集，再添加文档。</p>}</aside>
      <section className="bank-documents" aria-label="八股文档">
        {detail ? <>
          <header className="library-list__head"><div><h2>{detail.title}</h2><p className="field__hint">支持 PDF、DOCX、TXT、MD，可一次上传多份。</p></div>
            <button type="button" className="button button--primary button--small" disabled={busy || offline} onClick={() => picker.current?.click()}>添加八股文档</button></header>
          <input ref={picker} type="file" hidden multiple accept=".pdf,.docx,.txt,.md" aria-label="上传八股文档" onChange={e => { const files = Array.from(e.target.files || []); e.target.value = ''; void upload(files); }} />
          <div className="bank-tools"><button type="button" className="button button--ghost button--small" disabled={busy || offline} onClick={() => { setRenaming(!renaming); setRename(detail.title); }}>重命名题集</button><button type="button" className="button button--ghost button--small" disabled={busy || offline} onClick={() => setConfirm('bank')}>删除题集</button></div>
          {renaming && <form className="bank-create" onSubmit={e => { e.preventDefault(); void act(async () => { await api.renameQuestionBank(selected, rename.trim()); setDetail(await api.getQuestionBank(selected)); await refresh(); setRenaming(false); }); }}><input className="field__input" aria-label="八股集名称" value={rename} maxLength={120} onChange={e => setRename(e.target.value)} /><button className="button button--ghost" disabled={busy || !rename.trim()}>保存名称</button></form>}
          {confirm === 'bank' && <div className="notice notice--warn">删除题集及其中全部文档？已开始的面试不受影响。<button type="button" className="button button--ghost button--small" disabled={busy} onClick={() => void act(async () => { await api.deleteQuestionBank(selected); const rows = await refresh(); setSelected(rows[0]?.id || ''); setConfirm(''); })}>确认删除题集</button><button type="button" className="button button--ghost button--small" onClick={() => setConfirm('')}>取消</button></div>}
          <ul className="library-list">{detail.documents.map(doc => <li className="library-item" key={doc.id}><div className="library-item__info"><h3>{doc.filename}</h3><p>{doc.character_count.toLocaleString()} 字 · 已解析</p></div>
            {confirm === doc.id ? <div className="bank-tools"><button type="button" className="button button--ghost button--small" disabled={busy} onClick={() => void act(async () => { await api.deleteBankDocument(selected, doc.id); setDetail(await api.getQuestionBank(selected)); await refresh(); setConfirm(''); })}>确认删除文档</button><button type="button" className="button button--ghost button--small" onClick={() => setConfirm('')}>取消</button></div> : <button type="button" className="button button--ghost button--small" disabled={busy || offline} onClick={() => setConfirm(doc.id)}>删除文档</button>}</li>)}</ul>
          {!detail.documents.length && <div className="library-empty">题集已创建，添加文档后即可在八股技术面或压力面中选择。</div>}
        </> : <div className="library-empty">{selected ? '正在加载文档…' : '选择一个八股集，管理其中的文档。'}</div>}
      </section>
    </div>}
  </div>;
}
