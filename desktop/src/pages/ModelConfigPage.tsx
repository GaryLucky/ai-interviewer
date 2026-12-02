/** Model configuration hub for both the interviewer LLM and its voice. */

import { useCallback, useEffect, useState, type ReactElement } from 'react';

import { ModelConfigForm } from '../features/model-config/ModelConfigForm';
import { VoiceConfigForm } from '../features/model-config/VoiceConfigForm';
import { StorageConfigForm } from '../features/model-config/StorageConfigForm';
import { BackendConfigForm } from '../features/model-config/BackendConfigForm';
import { ApiError, api } from '../lib/api/client';
import type { ModelConfigResponse, StorageConfigResponse, VoiceConfigResponse } from '../lib/api/types';

interface Props {
  onHealthRefresh: () => void;
}

type ConfigTab = 'backend' | 'storage' | 'llm' | 'voice';

export function ModelConfigPage({ onHealthRefresh }: Props): ReactElement {
  const [tab, setTab] = useState<ConfigTab>('backend');
  const [modelConfig, setModelConfig] = useState<ModelConfigResponse | null>(null);
  const [voiceConfig, setVoiceConfig] = useState<VoiceConfigResponse | null>(null);
  const [storageConfig, setStorageConfig] = useState<StorageConfigResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async (): Promise<void> => {
    setLoading(true);
    setError(null);
    try {
      const [model, voice, storage] = await Promise.all([
        api.getModelConfig(), api.getVoiceConfig(), api.getStorageConfig(),
      ]);
      setModelConfig(model);
      setVoiceConfig(voice);
      setStorageConfig(storage);
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : '无法读取系统配置。');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleModelChanged = useCallback(
    (next: ModelConfigResponse) => {
      setModelConfig(next);
      onHealthRefresh();
    },
    [onHealthRefresh],
  );

  const handleVoiceChanged = useCallback(
    (next: VoiceConfigResponse) => {
      setVoiceConfig(next);
      onHealthRefresh();
    },
    [onHealthRefresh],
  );

  const handleStorageChanged = useCallback(
    (next: StorageConfigResponse) => {
      setStorageConfig(next);
      onHealthRefresh();
    },
    [onHealthRefresh],
  );

  const handleBackendChanged = useCallback(() => {
    onHealthRefresh();
    void load();
  }, [load, onHealthRefresh]);

  const renderRemoteConfig = (): ReactElement => {
    if (loading) return <p className="loading config-hub__loading">正在读取后端配置…</p>;
    if (error || !modelConfig || !voiceConfig || !storageConfig) {
      return (
        <div className="config-hub__remote-error">
          <p className="notice notice--error">{error ?? '无法读取系统配置。请先检查后端连接地址。'}</p>
          <button type="button" className="button button--primary" onClick={() => void load()}>重试连接</button>
        </div>
      );
    }
    if (tab === 'storage') {
      return <StorageConfigForm config={storageConfig} onChanged={handleStorageChanged} />;
    }
    if (tab === 'voice') {
      return <VoiceConfigForm config={voiceConfig} onChanged={handleVoiceChanged} />;
    }
    return <ModelConfigForm config={modelConfig} onChanged={handleModelChanged} />;
  };

  return (
    <div className="page page--config">
      <div className="config-tabs" role="tablist" aria-label="系统配置类型">
        <button type="button" role="tab" aria-selected={tab === 'backend'} className={`config-tabs__item${tab === 'backend' ? ' config-tabs__item--active' : ''}`} onClick={() => setTab('backend')}>
          <span>后端连接</span>
        </button>
        <button type="button" role="tab" aria-selected={tab === 'storage'} className={`config-tabs__item${tab === 'storage' ? ' config-tabs__item--active' : ''}`} onClick={() => setTab('storage')}>
          <span>数据存储</span>
        </button>
        <button type="button" role="tab" aria-selected={tab === 'voice'} className={`config-tabs__item${tab === 'voice' ? ' config-tabs__item--active' : ''}`} onClick={() => setTab('voice')}>
          <span>语音模型</span>
        </button>
        <button type="button" role="tab" aria-selected={tab === 'llm'} className={`config-tabs__item${tab === 'llm' ? ' config-tabs__item--active' : ''}`} onClick={() => setTab('llm')}>
          <span>大语言模型</span>
        </button>
      </div>

      {tab === 'backend' ? <BackendConfigForm onChanged={handleBackendChanged} /> : renderRemoteConfig()}
    </div>
  );
}
