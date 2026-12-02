/**
 * Lifecycle manager for the bundled Python FastAPI backend.
 *
 * In packaged builds (`MIRROR.exe` / `MIRROR.app`), the standalone backend
 * binary is shipped under `process.resourcesPath/backend`. When the desktop app
 * starts, we probe `http://127.0.0.1:8000/health` first so an already-running
 * external/Docker backend is respected; otherwise we spawn the bundled server
 * with writable user data stored under Electron's `userData/backend-data`.
 */

import { app } from 'electron';
import { ChildProcess, spawn, spawnSync } from 'node:child_process';
import { createWriteStream, existsSync, mkdirSync, type WriteStream } from 'node:fs';
import http from 'node:http';
import path from 'node:path';

const DEFAULT_HOST = '127.0.0.1';
const DEFAULT_PORT = 8000;
const BINARY_NAME =
  process.platform === 'win32' ? 'ai-interviewer-backend.exe' : 'ai-interviewer-backend';

let backendProcess: ChildProcess | null = null;
let logStream: WriteStream | null = null;
let stopping = false;

function bundledBackendPath(): string | null {
  if (!app.isPackaged) {
    return null;
  }
  const candidate = path.join(process.resourcesPath, 'backend', BINARY_NAME);
  return existsSync(candidate) ? candidate : null;
}

function isLocalBackendAlreadyRunning(): Promise<boolean> {
  return new Promise((resolve) => {
    const req = http.get(
      {
        host: DEFAULT_HOST,
        port: DEFAULT_PORT,
        path: '/health',
        timeout: 600,
      },
      (res) => {
        res.resume();
        resolve((res.statusCode ?? 0) >= 200 && (res.statusCode ?? 0) < 300);
      },
    );
    req.on('error', () => resolve(false));
    req.on('timeout', () => {
      req.destroy();
      resolve(false);
    });
  });
}

export async function startBundledBackend(): Promise<void> {
  if (backendProcess || stopping) {
    return;
  }

  const binaryPath = bundledBackendPath();
  if (!binaryPath) {
    return;
  }

  if (await isLocalBackendAlreadyRunning()) {
    return;
  }

  const dataDir = path.join(app.getPath('userData'), 'backend-data');
  mkdirSync(dataDir, { recursive: true });

  const logPath = path.join(dataDir, 'backend.log');
  logStream = createWriteStream(logPath, { flags: 'a' });
  logStream.write(`\n--- Starting bundled backend at ${new Date().toISOString()} ---\n`);

  const child = spawn(binaryPath, [], {
    cwd: dataDir,
    env: {
      ...process.env,
      AI_INTERVIEWER_DATA_DIR: dataDir,
      AI_INTERVIEWER_HOST: DEFAULT_HOST,
      AI_INTERVIEWER_PORT: String(DEFAULT_PORT),
      PYTHONUNBUFFERED: '1',
    },
    windowsHide: true,
    stdio: ['ignore', 'pipe', 'pipe'],
  });

  backendProcess = child;

  child.stdout?.on('data', (chunk: Buffer) => {
    logStream?.write(chunk);
  });
  child.stderr?.on('data', (chunk: Buffer) => {
    logStream?.write(chunk);
  });

  child.on('error', (err) => {
    logStream?.write(`Backend process error: ${err.message}\n`);
    if (backendProcess === child) {
      backendProcess = null;
    }
  });

  child.on('exit', (code, signal) => {
    logStream?.write(`Backend exited (code=${String(code)}, signal=${String(signal)})\n`);
    if (backendProcess === child) {
      backendProcess = null;
    }
  });
}

export function stopBundledBackend(): void {
  stopping = true;
  const child = backendProcess;
  backendProcess = null;

  if (child && !child.killed) {
    try {
      if (process.platform === 'win32' && child.pid) {
        spawnSync('taskkill', ['/pid', String(child.pid), '/T', '/F'], {
          windowsHide: true,
        });
      } else {
        child.kill('SIGTERM');
      }
    } catch {
      try {
        child.kill();
      } catch {
        // Process already exited.
      }
    }
  }

  if (logStream) {
    logStream.end();
    logStream = null;
  }
}
