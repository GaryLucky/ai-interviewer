import type { ReactElement } from 'react';

import type { MaterialKind, MaterialSummary } from '../../lib/api/types';
import { useMaterialCatalog } from './useMaterialCatalog';

interface Props {
  kind: MaterialKind;
  selected: MaterialSummary | null;
  disabled: boolean;
  onSelect: (material: MaterialSummary | null) => void;
  onManage: () => void;
}

export function MaterialSelect({ kind, selected, disabled, onSelect, onManage }: Props): ReactElement {
  const { items, nextOffset, loading, error, refresh, loadMore } = useMaterialCatalog(kind);
  const label = kind === 'resume' ? '简历' : '岗位 JD';
  return (
    <div className="material-select">
      <div className="material-select__head">
        <label className="field__label" htmlFor={`select-${kind}`}>{label}</label>
        <button type="button" className="button button--ghost button--small" onClick={onManage} disabled={disabled}>管理{label}</button>
      </div>
      <select id={`select-${kind}`} className="field__input" value={selected?.id ?? ''} disabled={disabled || loading}
        onChange={(event) => onSelect(items.find((item) => item.id === event.target.value) ?? null)}>
        <option value="">{loading ? '正在读取…' : `请选择已上传的${label}`}</option>
        {selected && !items.some((item) => item.id === selected.id) && <option value={selected.id}>{selected.title}</option>}
        {items.map((item) => <option value={item.id} key={item.id}>{item.title}</option>)}
      </select>
      {!loading && !items.length && !error && <p className="field__hint">还没有{label}，请先到{label}库上传。</p>}
      {error && <p className="notice notice--error" role="alert">{error}</p>}
      {(error || nextOffset !== null) && <div className="material-select__tools">
        {error && <button type="button" className="button button--ghost button--small" disabled={disabled || loading} onClick={() => void refresh()}>重新读取</button>}
        {nextOffset !== null && <button type="button" className="button button--ghost button--small" disabled={disabled || loading} onClick={() => void loadMore()}>加载更多</button>}
      </div>}
    </div>
  );
}
