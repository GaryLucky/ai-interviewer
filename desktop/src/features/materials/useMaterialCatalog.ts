import { useCallback, useEffect, useRef, useState } from 'react';

import { api } from '../../lib/api/client';
import type { MaterialKind, MaterialSummary } from '../../lib/api/types';

export function useMaterialCatalog(kind: MaterialKind) {
  const [items, setItems] = useState<MaterialSummary[]>([]);
  const [nextOffset, setNextOffset] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const generation = useRef(0);

  const load = useCallback(async (offset = 0): Promise<void> => {
    const current = ++generation.current;
    setLoading(true); setError('');
    try {
      const page = await api.listMaterials(kind, offset);
      if (generation.current !== current) return;
      if (!page || !Array.isArray(page.items)) throw new Error('材料列表格式不正确，请刷新重试。');
      setItems((previous) => {
        const combined = offset ? [...previous, ...page.items] : page.items;
        return [...new Map(combined.map((item) => [item.id, item])).values()];
      });
      setNextOffset(page.next_offset);
    } catch (cause) {
      if (generation.current === current) setError(cause instanceof Error ? cause.message : '材料列表读取失败，请重试。');
    } finally {
      if (generation.current === current) setLoading(false);
    }
  }, [kind]);

  useEffect(() => {
    setItems([]); setNextOffset(null);
    void load();
    return () => { generation.current += 1; };
  }, [load]);

  return { items, nextOffset, loading, error, refresh: () => load(), loadMore: () => nextOffset !== null ? load(nextOffset) : Promise.resolve() };
}
