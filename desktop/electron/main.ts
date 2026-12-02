/**
 * Electron main process.
 *
 * Two things here are load-bearing for the voice features, and both fail
 * silently if omitted:
 *
 * 1. **Microphone permission.** Electron denies `media` by default, so
 *    `getUserMedia` rejects with no useful message unless a permission
 *    handler grants it.
 * 2. **A secure context in production.** `file://` is not a secure context,
 *    so `getUserMedia` and `navigator.mediaDevices` are unavailable in a
 *    packaged build. The custom `app://` scheme below is registered as
 *    `secure: true` to fix that. In dev the Vite server is already
 *    `http://127.0.0.1`, which Chromium treats as trustworthy.
 */

import { app, BrowserWindow, ipcMain, net, protocol, session, shell } from 'electron';
import { existsSync } from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

import { startBundledBackend, stopBundledBackend } from './backendManager';

const RENDERER_DIST = path.join(__dirname, '..', 'dist');
const DEV_SERVER_URL = process.env.VITE_DEV_SERVER_URL ?? 'http://127.0.0.1:5173';

/**
 * Use the dev server when explicitly asked, or when there is no built
 * renderer to serve. `electron .` on a source checkout is never "packaged",
 * so `app.isPackaged` alone cannot tell the two modes apart.
 */
const useDevServer =
  process.argv.includes('--dev') || !existsSync(path.join(RENDERER_DIST, 'index.html'));

protocol.registerSchemesAsPrivileged([
  {
    scheme: 'app',
    privileges: {
      standard: true,
      // Marks the origin as trustworthy, which is what makes getUserMedia
      // and the Web Speech API available in a packaged build.
      secure: true,
      supportFetchAPI: true,
      stream: true,
    },
  },
]);

function registerAppProtocol(): void {
  protocol.handle('app', (request) => {
    const { pathname } = new URL(request.url);
    const relative = decodeURIComponent(pathname === '/' ? '/index.html' : pathname);
    const resolved = path.join(RENDERER_DIST, relative);

    // Refuse anything that escapes the bundle directory.
    if (!resolved.startsWith(RENDERER_DIST)) {
      return new Response('Forbidden', { status: 403 });
    }
    if (!existsSync(resolved)) {
      // Single-page app: unknown paths fall back to the shell.
      return net.fetch(pathToFileURL(path.join(RENDERER_DIST, 'index.html')).toString());
    }
    return net.fetch(pathToFileURL(resolved).toString());
  });
}

function grantMediaPermissions(): void {
  // This is a local, single-user tool whose core feature is recording the
  // user's own voice, so `media` is granted rather than prompted for. Electron
  // denies it by default, and a denied request surfaces as an opaque
  // getUserMedia failure rather than a permission dialog.
  session.defaultSession.setPermissionRequestHandler((_contents, permission, callback) => {
    callback(permission === 'media');
  });
  session.defaultSession.setPermissionCheckHandler(
    (_contents, permission) => permission === 'media',
  );
}

function createWindow(): void {
  const window = new BrowserWindow({
    width: 1360,
    height: 900,
    minWidth: 1080,
    minHeight: 720,
    backgroundColor: '#0a1424',
    show: false,
    // The design ships its own title bar with the brand, the current page and
    // the window buttons, so the OS chrome is removed. That means the renderer
    // owns dragging and the window controls — see `registerWindowControls`.
    frame: false,
    autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: false,
      // Chromium's built-in PDF viewer renders original resume documents.
      plugins: true,
    },
  });

  // Keep the renderer's maximise/restore icon in sync when the window is
  // resized by other means (double-clicking the drag region, OS snapping).
  const notifyMaximised = (): void => {
    window.webContents.send('window:maximised-changed', window.isMaximized());
  };
  window.on('maximize', notifyMaximised);
  window.on('unmaximize', notifyMaximised);

  // Avoid a white flash before the stage renders.
  window.once('ready-to-show', () => window.show());

  // External links open in the real browser, never in the app shell.
  window.webContents.setWindowOpenHandler(({ url }) => {
    void shell.openExternal(url);
    return { action: 'deny' };
  });

  if (useDevServer) {
    void window.loadURL(DEV_SERVER_URL);
    window.webContents.openDevTools({ mode: 'detach' });
  } else {
    void window.loadURL('app://bundle/index.html');
  }
}

/**
 * Window controls for the custom title bar.
 *
 * Each handler resolves the window from the *event sender* rather than closing
 * over one, so this keeps working if a second window is ever opened.
 */
function registerWindowControls(): void {
  ipcMain.on('window:minimize', (event) => {
    BrowserWindow.fromWebContents(event.sender)?.minimize();
  });

  ipcMain.on('window:toggle-maximize', (event) => {
    const window = BrowserWindow.fromWebContents(event.sender);
    if (!window) return;
    // Toggle rather than maximise, so the button behaves like the OS one.
    if (window.isMaximized()) window.unmaximize();
    else window.maximize();
  });

  ipcMain.on('window:close', (event) => {
    BrowserWindow.fromWebContents(event.sender)?.close();
  });

  ipcMain.handle('window:is-maximized', (event) => {
    return BrowserWindow.fromWebContents(event.sender)?.isMaximized() ?? false;
  });
}

void app.whenReady().then(() => {
  void startBundledBackend();
  registerAppProtocol();
  grantMediaPermissions();
  registerWindowControls();
  createWindow();

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on('before-quit', () => {
  stopBundledBackend();
});

app.on('will-quit', () => {
  stopBundledBackend();
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') app.quit();
});
