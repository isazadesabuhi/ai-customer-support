import { cpSync, existsSync } from 'node:fs';

const standaloneServer = '.next/standalone/server.js';
if (!existsSync(standaloneServer)) {
  throw new Error('Build the production frontend before running browser tests.');
}

cpSync('.next/static', '.next/standalone/.next/static', { recursive: true, force: true });
cpSync('public', '.next/standalone/public', { recursive: true, force: true });
