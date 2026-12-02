import { useEffect, useRef, useState, type ReactElement } from 'react';

import { ApiError, api } from '../../lib/api/client';
import type { VoiceConfigResponse, VoiceConfigUpdate, VoiceProvider } from '../../lib/api/types';

interface Props {
  config: VoiceConfigResponse;
  onChanged: (next: VoiceConfigResponse) => void;
}

const PROVIDERS: Array<{ id: VoiceProvider; label: string; hint: string }> = [
  { id: 'melo', label: 'MeloTTS', hint: '本地中英混读 · 44.1 kHz' },
  { id: 'piper', label: 'Piper', hint: '轻量本地中文语音' },
  { id: 'browser', label: '系统语音', hint: '使用 Windows / Chromium 音色' },
];

const SAMPLE_TEXT = '你好，我是林澈。请介绍一下你在 Python 和 FastAPI 项目中的性能优化经验。';

export function VoiceConfigForm({ config, onChanged }: Props): ReactElement {
  const [provider, setProvider] = useState<VoiceProvider>(config.provider);
  const [modelPath, setModelPath] = useState(config.model_path);
  const [speed, setSpeed] = useState(config.speed);
  const [sampleText, setSampleText] = useState(SAMPLE_TEXT);
  const [busy, setBusy] = useState<'preview' | 'save' | 'reset' | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const audioUrlRef = useRef<string | null>(null);

  useEffect(() => {
    setProvider(config.provider);
    setModelPath(config.model_path);
    setSpeed(config.speed);
  }, [config]);

  useEffect(
    () => () => {
      audioRef.current?.pause();
      if (audioUrlRef.current) URL.revokeObjectURL(audioUrlRef.current);
    },
    [],
  );

  const payload = (): VoiceConfigUpdate => ({ provider, model_path: modelPath, speed });

  const run = async (
    kind: 'preview' | 'save' | 'reset',
    action: () => Promise<void>,
  ): Promise<void> => {
    setBusy(kind);
    setError(null);
    setNotice(null);
    try {
      await action();
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : '操作失败，请检查本地语音依赖。');
    } finally {
      setBusy(null);
    }
  };

  const preview = async (): Promise<void> => {
    const blob = await api.previewVoice(payload(), sampleText);
    audioRef.current?.pause();
    if (audioUrlRef.current) URL.revokeObjectURL(audioUrlRef.current);
    const url = URL.createObjectURL(blob);
    const audio = new Audio(url);
    audioUrlRef.current = url;
    audioRef.current = audio;
    await audio.play();
    setNotice('正在播放试听语音。');
  };

  return (
    <div className="config voice-config">
      <section className="card-block config__card">
        <h3 className="card-block__title">
          <span className="card-block__step">01</span>
          选择语音后端
        </h3>
        <div className="config__providers voice-config__providers">
          {PROVIDERS.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`provider${provider === item.id ? ' provider--active' : ''}`}
              onClick={() => {
                setProvider(item.id);
                setNotice(null);
              }}
              aria-pressed={provider === item.id}
            >
              <span className="provider__label">{item.label}</span>
              <span className="provider__hint">{item.hint}</span>
            </button>
          ))}
        </div>
      </section>

      <section className="card-block config__card">
        <h3 className="card-block__title">
          <span className="card-block__step">02</span>
          试听与应用
        </h3>
        {provider !== 'browser' && (
          <label className="field">
            <span className="field__label">
              自定义模型路径（可选）
            </span>
            <input
              className="field__input"
              value={modelPath}
              onChange={(event) => setModelPath(event.target.value)}
              placeholder="留空自动下载并识别模型"
              spellCheck={false}
            />
            <span className="field__hint">
              {provider === 'melo' ? (
                '留空时会自动下载到 backend/models/tts，并识别包含 model.onnx、lexicon.txt 和 tokens.txt 的模型目录。'
              ) : 'Piper 可填写本地 .onnx 文件路径。'}
            </span>
          </label>
        )}
        {provider === 'melo' && (
          <label className="field">
            <span className="field__label">语速 · {speed.toFixed(2)}×</span>
            <input
              type="range"
              min="0.5"
              max="2"
              step="0.05"
              value={speed}
              onChange={(event) => setSpeed(Number(event.target.value))}
            />
            <span className="field__hint">1.00× 为模型原速；数值越大，朗读越快。</span>
          </label>
        )}
        <label className="field">
          <span className="field__label">试听文本</span>
          <textarea
            className="field__input voice-config__sample"
            value={sampleText}
            onChange={(event) => setSampleText(event.target.value)}
          />
        </label>
      </section>

      {error && <p className="notice notice--error">{error}</p>}
      {notice && <p className="notice notice--ok">{notice}</p>}

      <div className="config__actions">
        <button
          type="button"
          className="button button--ghost"
          onClick={() => void run('reset', async () => onChanged(await api.resetVoiceConfig()))}
          disabled={busy !== null || !config.overridden_by_file}
        >
          {busy === 'reset' ? '恢复中…' : '恢复 .env 配置'}
        </button>
        <span className="config__spacer" />
        <button
          type="button"
          className="button button--ghost"
          onClick={() => void run('preview', preview)}
          disabled={busy !== null || !sampleText.trim() || provider === 'browser'}
        >
          {busy === 'preview' ? '生成中…' : '试听声音'}
        </button>
        <button
          type="button"
          className="button button--primary"
          onClick={() => void run('save', async () => onChanged(await api.saveVoiceConfig(payload())))}
          disabled={busy !== null}
        >
          {busy === 'save' ? '保存中…' : '保存并立即生效'}
        </button>
      </div>

      <p className="config__footer">
        配置写入 <code>{config.config_path}</code>。MeloTTS 首次使用时会自动下载并检测本地模型。
      </p>
    </div>
  );
}
