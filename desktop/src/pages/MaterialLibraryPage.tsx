import { useRef, useState, type ChangeEvent, type ReactElement } from 'react';

import { api } from '../lib/api/client';
import type { MaterialKind } from '../lib/api/types';
import { useMaterialCatalog } from '../features/materials/useMaterialCatalog';
import { MaterialPreview } from '../features/materials/MaterialPreview';

interface Props {
  kind: MaterialKind;
  offline: boolean;
  onConfigureInterview: () => void;
}

export function MaterialLibraryPage({ kind, offline, onConfigureInterview }: Props): ReactElement {
  const label = kind === 'resume' ? '简历' : '岗位 JD';
  const libraryTitle = kind === 'resume' ? '简历库' : '岗位 JD 库';
  const { items, loading, error: loadError, nextOffset, refresh, loadMore } = useMaterialCatalog(kind);
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState('');
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const [renamingId, setRenamingId] = useState('');
  const [name, setName] = useState('');
  const [deletingId, setDeletingId] = useState('');
  const [previewId, setPreviewId] = useState('');
  const fileInput = useRef<HTMLInputElement>(null);

  const upload = async (event: ChangeEvent<HTMLInputElement>): Promise<void> => {
    const files = Array.from(event.target.files ?? []);
    event.target.value = '';
    if (!files.length) return;
    setBusy(true); setError(''); setNotice('');
    const failures: string[] = [];
    const warnings: string[] = [];
    let saved = 0;
    try {
      for (const [index, file] of files.entries()) {
        setProgress(`正在上传 ${index + 1}/${files.length}：${file.name}`);
        try {
          const result = await api.uploadMaterial(kind, file);
          saved += 1;
          warnings.push(...result.warnings.map((message) => `${file.name}：${message}`));
        } catch (cause) { failures.push(`${file.name}：${cause instanceof Error ? cause.message : '上传失败'}`); }
      }
      setNotice(`已保存 ${saved} 份${label}。${warnings.join('；')}`);
      setError(failures.join('；'));
      await refresh();
    } finally { setBusy(false); setProgress(''); }
  };

  const rename = async (id: string): Promise<void> => {
    setBusy(true); setError(''); setNotice('');
    try {
      await api.renameMaterial(id, name.trim()); setRenamingId('');
      await refresh(); setNotice('名称已更新。');
    } catch (cause) { setError(cause instanceof Error ? cause.message : '重命名失败。'); }
    finally { setBusy(false); }
  };

  const remove = async (id: string): Promise<void> => {
    setBusy(true); setError(''); setNotice('');
    try {
      await api.deleteMaterial(id); setDeletingId('');
      await refresh(); setNotice('已删除，历史面试不受影响。');
    } catch (cause) { setError(cause instanceof Error ? cause.message : '删除失败。'); }
    finally { setBusy(false); }
  };

  return (
    <div className="page library-page">
      <header className="library-head">
        <div><p className="console-head__overline">MATERIAL LIBRARY / 材料管理</p><h1>{libraryTitle}</h1>
          <p className="console-head__subtitle">上传并保存不同版本，设置面试时直接选择。</p></div>
        <button type="button" className="button button--ghost" disabled={busy} onClick={onConfigureInterview}>去面试配置台</button>
      </header>
      {offline && <p className="notice notice--error">后端未连接，请连接后再上传。</p>}
      <section className="library-upload" aria-label={`上传${label}`}>
        <div><h2>上传{label}文件</h2><p>支持 PDF、DOCX、TXT、MD，可一次选择多份。文件名将作为默认名称。</p></div>
        <button type="button" className="button button--primary" disabled={busy || offline} onClick={() => fileInput.current?.click()}>{busy ? '处理中…' : kind === 'resume' ? '选择简历文件' : '选择岗位 JD 文件'}</button>
        <input ref={fileInput} aria-label={`上传${label}文件`} type="file" accept=".pdf,.docx,.txt,.md" multiple hidden onChange={(event) => void upload(event)} />
      </section>
      <div aria-live="polite">
        {progress && <p className="notice notice--ok">{progress}</p>}
        {notice && <p className="notice notice--ok" role="status">{notice}</p>}
        {(error || loadError) && <p className="notice notice--error" role="alert">{error || loadError}</p>}
      </div>
      <div className="library-list__head"><h2>已保存的{label}</h2>
        <button type="button" className="button button--ghost button--small" disabled={busy || loading} onClick={() => void refresh()}>刷新列表</button></div>
      {loading && !items.length && <p className="field__hint">正在读取材料…</p>}
      {!loading && !items.length && !loadError && <div className="library-empty">还没有保存的{label}，上传后即可在面试配置台选择。</div>}
      <ul className="library-list">
        {items.map((item) => (
          <li className="library-item" key={item.id}>
            <div className="library-item__info">
              {renamingId === item.id ? <div className="library-rename">
                <input className="field__input" aria-label="材料名称" value={name} maxLength={120} onChange={(event) => setName(event.target.value)} disabled={busy} />
                <button type="button" className="button button--primary button--small" disabled={busy || !name.trim()} onClick={() => void rename(item.id)}>保存名称</button>
                <button type="button" className="button button--ghost button--small" disabled={busy} onClick={() => setRenamingId('')}>取消</button>
              </div> : <h3>{item.title}</h3>}
              <p>{item.source_filename || '已保存材料'} · {item.character_count.toLocaleString()} 字 · {new Date(item.updated_at).toLocaleDateString('zh-CN')}</p>
            </div>
            <div className="library-item__actions">
              <button type="button" className="button button--ghost button--small" disabled={busy || offline} onClick={() => setPreviewId(item.id)}>查看{label}</button>
              {deletingId === item.id ? <>
                <span className="field__hint">删除后无法在新面试中选择</span>
                <button type="button" className="button button--ghost button--small" disabled={busy} onClick={() => void remove(item.id)}>确认删除</button>
                <button type="button" className="button button--ghost button--small" disabled={busy} onClick={() => setDeletingId('')}>取消删除</button>
              </> : <>
                <button type="button" className="button button--ghost button--small" disabled={busy || offline} onClick={() => { setRenamingId(item.id); setName(item.title); }}>重命名</button>
                <button type="button" className="button button--ghost button--small" disabled={busy || offline} onClick={() => setDeletingId(item.id)}>删除</button>
              </>}
            </div>
          </li>
        ))}
      </ul>
      {nextOffset !== null && <button type="button" className="button button--ghost" disabled={busy || loading} onClick={() => void loadMore()}>加载更多</button>}
      {previewId && <MaterialPreview key={previewId} id={previewId} label={label} onClose={() => setPreviewId('')} />}
    </div>
  );
}
