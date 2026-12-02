/**
 * Cross-platform helper invoked by `npm run dist:backend` so Windows and macOS
 * builds automatically locate the right Python interpreter (PYTHON env var,
 * active conda environment, or system python/python3).
 */

import { spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const backendScript = path.resolve(__dirname, '..', '..', 'backend', 'scripts', 'build_backend.py');

function resolvePython() {
  if (process.env.PYTHON) {
    return process.env.PYTHON;
  }

  const isWin = process.platform === 'win32';
  const condaPrefix = process.env.CONDA_PREFIX;
  if (condaPrefix) {
    const candidate = isWin
      ? path.join(condaPrefix, 'python.exe')
      : path.join(condaPrefix, 'bin', 'python');
    if (existsSync(candidate)) {
      return candidate;
    }
  }

  if (isWin) {
    const home = os.homedir();
    for (const candidate of [
      path.join(home, 'miniconda3', 'envs', 'agent', 'python.exe'),
      path.join(home, 'anaconda3', 'envs', 'agent', 'python.exe'),
    ]) {
      if (existsSync(candidate)) {
        return candidate;
      }
    }
    return 'python';
  }

  return 'python3';
}

const pythonBin = resolvePython();
console.log(`[dist:backend] Using Python: ${pythonBin}`);

const result = spawnSync(pythonBin, [backendScript], {
  stdio: 'inherit',
});

if (result.error) {
  console.error(`[dist:backend] Failed to launch ${pythonBin}:`, result.error.message);
  process.exit(1);
}

process.exit(result.status ?? 1);
