/**
 * Ambient types for the preload bridge (see `electron/preload.ts`).
 *
 * Hand-written rather than imported from the main process: the two are
 * separate TypeScript projects (different `module` settings), so the renderer
 * cannot import across the boundary. Keep this in step with `DesktopBridge`
 * in `electron/preload.ts`.
 */

export {};

declare global {
  interface Window {
    /** Undefined when running in a plain browser rather than Electron. */
    desktop?: {
      readonly isElectron: true;
      readonly apiBaseUrl: string;
      readonly platform: string;
      readonly windowControls: {
        minimize: () => void;
        toggleMaximize: () => void;
        close: () => void;
        isMaximized: () => Promise<boolean>;
        onMaximisedChange: (listener: (maximised: boolean) => void) => () => void;
      };
    };
  }
}
