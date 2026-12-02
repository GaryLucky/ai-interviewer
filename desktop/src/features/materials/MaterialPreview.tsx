import { useEffect, useRef, useState } from 'react';

import { api } from '../../lib/api/client';
import type { SavedMaterial } from '../../lib/api/types';

export function MaterialPreview({ id, label, onClose }: { id: string; label: string; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [material, setMaterial] = useState<SavedMaterial | null>(null);
  const [pdfUrl, setPdfUrl] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [showText, setShowText] = useState(false);

  useEffect(() => {
    dialog.current?.showModal();
    let active = true;
    let objectUrl = '';
    void (async () => {
      try {
        const detail = await api.getMaterial(id);
        if (!active) return;
        setMaterial(detail);
        if (detail.has_source_file && /\.pdf$/i.test(detail.source_filename)) {
          const source = await api.getMaterialSource(id);
          if (!active) return;
          objectUrl = URL.createObjectURL(source);
          setPdfUrl(objectUrl);
        }
      } catch (cause) {
        if (active) setError(cause instanceof Error ? cause.message : '预览加载失败，请重试。');
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [id]);

  return (
    <dialog className="material-preview" ref={dialog} aria-labelledby="material-preview-title" onCancel={onClose}>
      <div className="material-preview__shell">
        <header className="material-preview__head">
          <div><h2 id="material-preview-title">{material?.title || `${label}详情`}</h2>
            <p>{material?.source_filename || '正在读取材料…'}</p></div>
          <div className="material-preview__actions">
            {pdfUrl && <button type="button" className="button button--ghost button--small" onClick={() => setShowText(!showText)}>{showText ? '查看原始 PDF' : '查看识别文字'}</button>}
            <button type="button" className="button button--ghost button--small" onClick={onClose} autoFocus>关闭预览</button>
          </div>
        </header>
        {loading && <p className="notice" role="status">正在加载预览…</p>}
        {error && <p className="notice notice--error" role="alert">{error}</p>}
        {!loading && material && <>
          {!material.has_source_file && <p className="material-preview__hint">这份材料上传时未保留原文件，当前显示识别文字。重新上传 PDF 后可查看原始排版。</p>}
          {pdfUrl && !showText
            ? <iframe className="material-preview__pdf" title={`${label}原始 PDF`} src={pdfUrl} />
            : <div className="material-preview__text" aria-label={`${label}识别文字`}>{material.text}</div>}
        </>}
      </div>
    </dialog>
  );
}
