import { useEffect, useState, type ReactElement } from 'react';

import { ApiError, api } from '../../lib/api/client';
import type {
  StorageConfigResponse,
  StorageProvider,
} from '../../lib/api/types';

interface Props {
  config: StorageConfigResponse;
  onChanged: (next: StorageConfigResponse) => void;
}

export function StorageConfigForm({ config, onChanged }: Props): ReactElement {
  const [provider, setProvider] = useState<StorageProvider>(config.configured_storage);
  const [sqlitePath, setSqlitePath] = useState(config.sqlite_database_path);
  const [databaseUrl, setDatabaseUrl] = useState('');
  const [busy, setBusy] = useState<'save' | 'reset' | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setProvider(config.configured_storage);
    setSqlitePath(config.sqlite_database_path);
    setDatabaseUrl('');
  }, [config]);

  const run = async (
    kind: 'save' | 'reset',
    action: () => Promise<StorageConfigResponse>,
  ): Promise<void> => {
    setBusy(kind);
    setError(null);
    try {
      onChanged(await action());
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : '保存存储配置失败。');
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="config">
      {config.fallback_reason && <p className="notice notice--warn">{config.fallback_reason}</p>}
      <p className="notice notice--ok">
        当前实际使用：<strong>{config.active_storage === 'postgres' ? 'PostgreSQL' : 'SQLite'}</strong>
      </p>

      <section className="card-block config__card">
        <h3 className="card-block__title"><span className="card-block__step">01</span>选择会话存储</h3>
        <div className="config__providers">
          <button type="button" className={`provider${provider === 'sqlite' ? ' provider--active' : ''}`} onClick={() => setProvider('sqlite')}>
            <span className="provider__label">本地 SQLite</span>
            <span className="provider__hint">零配置，保存到本地文件</span>
          </button>
          <button type="button" className={`provider${provider === 'postgres' ? ' provider--active' : ''}`} onClick={() => setProvider('postgres')}>
            <span className="provider__label">PostgreSQL</span>
            <span className="provider__hint">适合长期运行和后续多用户</span>
          </button>
        </div>
      </section>

      <section className="card-block config__card">
        <h3 className="card-block__title"><span className="card-block__step">02</span>存储参数</h3>
        {provider === 'sqlite' ? (
          <label className="field">
            <span className="field__label">SQLite 文件路径</span>
            <input className="field__input" value={sqlitePath} onChange={(event) => setSqlitePath(event.target.value)} spellCheck={false} />
            <span className="field__hint">当前解析位置：{config.sqlite_resolved_path}</span>
          </label>
        ) : (
          <label className="field">
            <span className="field__label">PostgreSQL 连接 URL</span>
            <input
              className="field__input"
              type="password"
              autoComplete="off"
              spellCheck={false}
              value={databaseUrl}
              onChange={(event) => setDatabaseUrl(event.target.value)}
              placeholder={config.database_url_source === 'infra_env'
                ? `已自动读取 infra/.env（${config.database_host_hint}）`
                : config.database_url_set
                  ? `已配置 ${config.database_host_hint}，留空不修改`
                  : 'postgresql://user:password@127.0.0.1:5432/database'}
            />
            <span className="field__hint">连接不可用时系统会自动使用 SQLite，不会阻止启动。</span>
          </label>
        )}
      </section>

      {error && <p className="notice notice--error">{error}</p>}
      <div className="page__actions">
        <button type="button" className="button button--ghost" disabled={busy !== null} onClick={() => void run('reset', api.resetStorageConfig)}>
          {busy === 'reset' ? '恢复中…' : '恢复 .env 配置'}
        </button>
        <button
          type="button"
          className="button button--primary"
          disabled={busy !== null}
          onClick={() => void run('save', () => api.saveStorageConfig({
            provider,
            sqlite_database_path: sqlitePath,
            ...(databaseUrl ? { database_url: databaseUrl } : {}),
          }))}
        >
          {busy === 'save' ? '切换中…' : '保存并切换'}
        </button>
      </div>
      <p className="field__hint">切换存储不会自动复制另一个数据库里的历史记录。</p>
    </div>
  );
}
