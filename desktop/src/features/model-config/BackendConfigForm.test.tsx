import { fireEvent, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { getBackendUrl } from '../../lib/backendConfig';
import { BackendConfigForm } from './BackendConfigForm';

beforeEach(() => {
  window.localStorage.clear();
});

describe('BackendConfigForm', () => {
  it('saves a custom address and switches the effective client immediately', () => {
    const changed = vi.fn();
    render(<BackendConfigForm onChanged={changed} />);

    fireEvent.change(screen.getByLabelText('后端 API 地址'), {
      target: { value: 'api.example.com:9000/' },
    });
    fireEvent.click(screen.getByRole('button', { name: '保存并切换' }));

    expect(getBackendUrl()).toBe('http://api.example.com:9000');
    expect(changed).toHaveBeenCalledOnce();
    expect(screen.getByText(/客户端请求已切换到新地址/)).toBeInTheDocument();
  });

  it('restores the Docker default address', () => {
    render(<BackendConfigForm onChanged={vi.fn()} />);
    fireEvent.change(screen.getByLabelText('后端 API 地址'), {
      target: { value: 'https://api.example.com' },
    });
    fireEvent.click(screen.getByRole('button', { name: '保存并切换' }));
    fireEvent.click(screen.getByRole('button', { name: '恢复默认' }));

    expect(getBackendUrl()).toBe('http://127.0.0.1:8000');
    expect(screen.getByText(/已恢复 Docker 默认连接地址/)).toBeInTheDocument();
  });
});
