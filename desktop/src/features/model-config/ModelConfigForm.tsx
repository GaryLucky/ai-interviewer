/**
 * The model configuration form.
 *
 * Two behaviours here are deliberate and worth not "simplifying" away:
 *
 * 1. **Switching provider clears the key field.** The backend refuses a
 *    provider change with no key (otherwise the previous provider's key is
 *    carried across and every call 401s), so the field has to be emptied
 *    rather than left showing a "saved" placeholder the user thinks applies.
 * 2. **Testing does not require saving.** The probe endpoint takes the pending
 *    values, so a user can verify a key before committing it.
 */

import { useEffect, useMemo, useState, type ReactElement } from 'react';

import { ApiError, api } from '../../lib/api/client';
import type {
  LlmProvider,
  ModelConfigResponse,
  ModelConfigUpdate,
  ModelTestResult,
} from '../../lib/api/types';

interface Props {
  config: ModelConfigResponse;
  /** Called after a successful save or reset so the shell can refresh /health. */
  onChanged: (next: ModelConfigResponse) => void;
}

const EFFORTS = ['low', 'medium', 'high'];

export function ModelConfigForm({ config, onChanged }: Props): ReactElement {
  const [provider, setProvider] = useState<LlmProvider>(config.provider);
  const [model, setModel] = useState(config.model);
  const [baseUrl, setBaseUrl] = useState(config.base_url);
  const [apiKey, setApiKey] = useState('');
  const [supportsImages, setSupportsImages] = useState<boolean | null>(
    config.supports_images_overridden ? config.supports_images : null,
  );
  const [timeoutSeconds, setTimeoutSeconds] = useState(config.request_timeout_seconds);
  const [maxAttempts, setMaxAttempts] = useState(config.max_attempts);
  const [effort, setEffort] = useState(config.default_effort);
  const [showAdvanced, setShowAdvanced] = useState(false);

  const [busy, setBusy] = useState<'save' | 'test' | 'reset' | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ModelTestResult | null>(null);

  const preset = useMemo(
    () => config.presets.find((item) => item.id === provider),
    [config.presets, provider],
  );

  // Re-sync when the server's view changes (a save, or a reset).
  useEffect(() => {
    setProvider(config.provider);
    setModel(config.model);
    setBaseUrl(config.base_url);
    setSupportsImages(config.supports_images_overridden ? config.supports_images : null);
    setTimeoutSeconds(config.request_timeout_seconds);
    setMaxAttempts(config.max_attempts);
    setEffort(config.default_effort);
    setApiKey('');
  }, [config]);

  const providerChanged = provider !== config.provider;
  const needsKey = provider !== 'echo' && (!config.api_key_set || providerChanged);

  const handleProviderChange = (next: LlmProvider): void => {
    setProvider(next);
    // Clear the key: it belongs to the old provider, and a stale "saved"
    // placeholder would hide that a new one is required.
    setApiKey('');
    setResult(null);
    const nextPreset = config.presets.find((item) => item.id === next);
    if (nextPreset) {
      // Pre-fill the new provider's endpoint and model so the form reflects
      // what the backend will apply when the fields are left at their default.
      setBaseUrl(nextPreset.default_base_url);
      setModel(nextPreset.default_model);
    }
  };

  const payload = (): ModelConfigUpdate => ({
    provider,
    model,
    base_url: baseUrl,
    // Empty means "keep the stored key" — the backend never sends one back.
    ...(apiKey ? { api_key: apiKey } : {}),
    supports_images: supportsImages,
    request_timeout_seconds: timeoutSeconds,
    max_attempts: maxAttempts,
    default_effort: effort,
  });

  const run = async (
    kind: 'save' | 'test' | 'reset',
    action: () => Promise<void>,
  ): Promise<void> => {
    setBusy(kind);
    setError(null);
    if (kind !== 'test') setResult(null);
    try {
      await action();
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : '操作失败，请重试。');
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="config">
      <section className="card-block config__card">
        <h3 className="card-block__title">
          <span className="card-block__step">01</span>
          选择接口
        </h3>

        <div className="config__providers">
          {config.presets.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`provider${provider === item.id ? ' provider--active' : ''}`}
              onClick={() => handleProviderChange(item.id)}
              aria-pressed={provider === item.id}
            >
              <span className="provider__label">{item.label}</span>
              <span className="provider__hint">
                {item.id === 'anthropic'
                  ? 'Claude 官方接口'
                  : item.id === 'echo'
                    ? '离线预设，无需 Key'
                    : item.id === 'openai_compatible'
                      ? '自填 Base URL'
                      : item.default_base_url.replace(/^https?:\/\//, '')}
              </span>
            </button>
          ))}
        </div>
      </section>

      <section className="card-block config__card">
        <h3 className="card-block__title">
          <span className="card-block__step">02</span>
          连接参数
        </h3>

        <label className="field">
          <span className="field__label">
            API Key
            {needsKey && <span className="field__required">必填</span>}
          </span>
          <input
            className="field__input"
            type="password"
            autoComplete="off"
            spellCheck={false}
            value={apiKey}
            onChange={(event) => setApiKey(event.target.value)}
            placeholder={
              provider === 'echo'
                ? '离线模式无需 API Key'
                : config.api_key_set && !providerChanged
                  ? `已保存（${config.api_key_hint}）— 留空则不修改`
                  : '粘贴 API Key'
            }
            disabled={provider === 'echo'}
          />
          <span className="field__hint">
            仅保存在本机后端，接口不会把它回传给界面。
          </span>
        </label>

        <label className="field">
          <span className="field__label">
            模型名称
            {preset?.model_required !== false && <span className="field__required">必填</span>}
          </span>
          <input
            className="field__input"
            type="text"
            value={model}
            onChange={(event) => setModel(event.target.value)}
            placeholder={preset?.default_model || '例如 gpt-4o、claude-opus-5'}
            spellCheck={false}
          />
          {preset?.default_model && (
            <span className="field__hint">留空则使用 {preset.default_model}</span>
          )}
        </label>

        <label className="field">
          <span className="field__label">Base URL</span>
          <input
            className="field__input"
            type="text"
            value={baseUrl}
            onChange={(event) => setBaseUrl(event.target.value)}
            placeholder={preset?.default_base_url || 'https://your-gateway/v1'}
            spellCheck={false}
          />
          <span className="field__hint">
            留空使用默认地址；填中转网关地址即可走代理。
          </span>
        </label>

        <label className="config__toggle">
          <input
            type="checkbox"
            checked={supportsImages ?? config.supports_images}
            onChange={(event) => setSupportsImages(event.target.checked)}
          />
          <span>
            该模型支持图片输入
            <span className="field__hint">
              {' '}
              决定首页能否直接粘贴 JD 截图。留空由后端按模型名自动判断
              {config.supports_images_overridden ? '（当前为手动指定）' : ''}。
            </span>
          </span>
        </label>
        {supportsImages !== null && (
          <button
            type="button"
            className="button button--ghost button--small"
            onClick={() => setSupportsImages(null)}
          >
            改回自动判断
          </button>
        )}
      </section>

      <section className="card-block config__card">
        <button
          type="button"
          className="config__disclosure"
          onClick={() => setShowAdvanced((previous) => !previous)}
          aria-expanded={showAdvanced}
        >
          <span className="card-block__step">03</span>
          高级设置
          <span className="config__chevron" aria-hidden="true">
            {showAdvanced ? '▾' : '▸'}
          </span>
        </button>

        {showAdvanced && (
          <div className="config__advanced">
            <label className="field">
              <span className="field__label">单次等待上限（秒）</span>
              <input
                className="field__input"
                type="number"
                min={5}
                max={300}
                value={timeoutSeconds}
                onChange={(event) => setTimeoutSeconds(Number(event.target.value))}
              />
              <span className="field__hint">
                被上游静默吞掉的请求，代价就是这么久。调小可以更快失败重试。
              </span>
            </label>

            <label className="field">
              <span className="field__label">重试次数</span>
              <input
                className="field__input"
                type="number"
                min={1}
                max={10}
                value={maxAttempts}
                onChange={(event) => setMaxAttempts(Number(event.target.value))}
              />
              <span className="field__hint">
                上游不稳定时这是最有效的杠杆；次数越多越不容易失败。
              </span>
            </label>

            <label className="field">
              <span className="field__label">推理强度</span>
              <select
                className="field__input"
                value={effort}
                onChange={(event) => setEffort(event.target.value)}
              >
                {EFFORTS.map((item) => (
                  <option key={item} value={item}>
                    {item}
                  </option>
                ))}
              </select>
            </label>
          </div>
        )}
      </section>

      {error && <p className="notice notice--error">{error}</p>}

      {result && (
        <p className={`notice ${result.ok ? 'notice--ok' : 'notice--error'}`}>
          {result.ok ? '✅ ' : '❌ '}
          {result.message}
          {result.ok && ` 耗时 ${result.elapsed_seconds.toFixed(1)} 秒 · ${result.model}`}
        </p>
      )}

      <div className="config__actions">
        <button
          type="button"
          className="button button--ghost"
          onClick={() => void run('reset', async () => {
            onChanged(await api.resetModelConfig());
            setResult(null);
          })}
          disabled={busy !== null || !config.overridden_by_file}
          title={config.overridden_by_file ? '删除保存的配置，回到 .env' : '当前已在用 .env 配置'}
        >
          {busy === 'reset' ? '恢复中…' : '恢复 .env 配置'}
        </button>

        <span className="config__spacer" />

        <button
          type="button"
          className="button button--ghost"
          onClick={() => void run('test', async () => {
            setResult(await api.testModelConfig(payload()));
          })}
          disabled={busy !== null}
        >
          {busy === 'test' ? '测试中…' : '测试连接'}
        </button>

        <button
          type="button"
          className="button button--primary"
          onClick={() => void run('save', async () => {
            onChanged(await api.saveModelConfig(payload()));
            setResult(null);
          })}
          disabled={busy !== null}
        >
          {busy === 'save' ? '保存中…' : '保存并立即生效'}
        </button>
      </div>

      <p className="config__footer">
        配置写入 <code>{config.config_path}</code>
        {config.overridden_by_file ? '（当前生效）' : '（尚未使用，当前为 .env 配置）'}。
        保存后无需重启后端。
      </p>
    </div>
  );
}
