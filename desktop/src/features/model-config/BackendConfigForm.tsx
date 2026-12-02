import { useState, type ReactElement } from 'react';

import {
  DEFAULT_BACKEND_URL,
  DOCKER_BACKEND_URL,
  getBackendUrl,
  getSavedBackendUrl,
  probeBackend,
  resetBackendUrl,
  saveBackendUrl,
} from '../../lib/backendConfig';

interface Props {
  onChanged: () => void;
}

export function BackendConfigForm({ onChanged }: Props): ReactElement {
  const [value, setValue] = useState(getSavedBackendUrl);
  const [effectiveUrl, setEffectiveUrl] = useState(getBackendUrl);
  const [busy, setBusy] = useState<'test' | 'save' | 'reset' | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const test = async (): Promise<void> => {
    setBusy('test');
    setError(null);
    setMessage(null);
    try {
      const health = await probeBackend(value);
      setMessage(`连接成功：${health.app} · 存储 ${health.session_storage}`);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : '后端连接测试失败。');
    } finally {
      setBusy(null);
    }
  };

  const save = (): void => {
    setBusy('save');
    setError(null);
    setMessage(null);
    try {
      const next = saveBackendUrl(value);
      setEffectiveUrl(next);
      setValue(getSavedBackendUrl());
      setMessage('连接地址已保存，客户端请求已切换到新地址。');
      onChanged();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : '保存后端地址失败。');
    } finally {
      setBusy(null);
    }
  };

  const reset = (): void => {
    setBusy('reset');
    setError(null);
    try {
      const next = resetBackendUrl();
      setValue('');
      setEffectiveUrl(next);
      setMessage('已恢复 Docker 默认连接地址。');
      onChanged();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : '恢复默认地址失败。');
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="config backend-config">
      <p className="notice notice--ok">
        当前请求地址：<strong>{effectiveUrl}</strong>
      </p>

      <section className="card-block config__card">
        <h3 className="card-block__title"><span className="card-block__step">01</span>客户端连接地址</h3>
        <div className="field">
          <label className="field__label" htmlFor="backend-api-url">后端 API 地址</label>
          <input
            id="backend-api-url"
            className="field__input"
            type="url"
            autoComplete="off"
            spellCheck={false}
            aria-describedby="backend-api-url-hint"
            value={value}
            onChange={(event) => setValue(event.target.value)}
            placeholder={DEFAULT_BACKEND_URL}
          />
          <span className="field__hint" id="backend-api-url-hint">
            留空使用默认地址 {DOCKER_BACKEND_URL}，与项目 Docker Compose 的默认端口一致。无需填写 <code>/api/v1</code>。
          </span>
        </div>
      </section>

      <section className="card-block config__card backend-config__guide">
        <h3 className="card-block__title"><span className="card-block__step">02</span>连接说明</h3>
        <p>本机 Docker 部署直接保持为空；远程部署可填写类似 <code>https://interview-api.example.com</code> 的地址。</p>
        <p>该设置只保存在当前客户端，不会上传到后端，也不会写入项目配置文件。</p>
      </section>

      {message && <p className="notice notice--ok">{message}</p>}
      {error && <p className="notice notice--error">{error}</p>}

      <div className="config__actions">
        <button type="button" className="button button--ghost" disabled={busy !== null} onClick={reset}>
          {busy === 'reset' ? '恢复中…' : '恢复默认'}
        </button>
        <span className="config__spacer" />
        <button type="button" className="button button--ghost" disabled={busy !== null} onClick={() => void test()}>
          {busy === 'test' ? '测试中…' : '测试连接'}
        </button>
        <button type="button" className="button button--primary" disabled={busy !== null} onClick={save}>
          {busy === 'save' ? '保存中…' : '保存并切换'}
        </button>
      </div>
    </div>
  );
}
