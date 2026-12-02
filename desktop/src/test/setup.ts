import '@testing-library/jest-dom/vitest';

import { cleanup } from '@testing-library/react';
import { afterEach } from 'vitest';

// React Testing Library only auto-registers cleanup when test globals are
// enabled; this project imports `describe`/`it` explicitly, so do it here.
afterEach(cleanup);
