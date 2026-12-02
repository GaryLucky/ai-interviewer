/**
 * Preload bridge.
 *
 * Deliberately tiny. The renderer needs the API base URL and, since the window
 * is frameless, the window controls. Passing the base URL from the main process
 * (rather than baking it into the bundle with a VITE_ variable) means a
 * packaged build can be pointed at a different backend without rebuilding the
 * renderer.
 */

import { contextBridge, ipcRenderer } from 'electron';

export interface WindowControls {
  minimize: () => void;
  toggleMaximize: () => void;
  close: () => void;
  /** Resolves the current state, for the initial render. */
  isMaximized: () => Promise<boolean>;
  /** Fires when the window is maximised or restored by any means. */
  onMaximisedChange: (listener: (maximised: boolean) => void) => () => void;
}

export interface DesktopBridge {
  readonly isElectron: true;
  readonly apiBaseUrl: string;
  readonly platform: string;
  readonly windowControls: WindowControls;
}

const bridge: DesktopBridge = {
  isElectron: true,
  apiBaseUrl: process.env.API_BASE_URL ?? 'http://127.0.0.1:8000',
  platform: process.platform,
  windowControls: {
    minimize: () => ipcRenderer.send('window:minimize'),
    toggleMaximize: () => ipcRenderer.send('window:toggle-maximize'),
    close: () => ipcRenderer.send('window:close'),
    isMaximized: () => ipcRenderer.invoke('window:is-maximized') as Promise<boolean>,
    onMaximisedChange: (listener) => {
      // The raw IpcRendererEvent must not cross the bridge — it carries a
      // reference to the sender. Forward only the boolean payload.
      const handler = (_event: unknown, maximised: boolean): void => listener(maximised);
      ipcRenderer.on('window:maximised-changed', handler);
      return () => {
        ipcRenderer.removeListener('window:maximised-changed', handler);
      };
    },
  },
};

contextBridge.exposeInMainWorld('desktop', bridge);
