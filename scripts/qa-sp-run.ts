/** Bind a SP acceptance CLI to its own retained QA environment before imports run. */
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';

type QaState = {
  project: string;
  env_file: string;
  base_url: string;
  database_port: number;
  publication?: string;
  sp_acceptance?: { base_manifest_sha256?: string; overlay_manifest_sha256?: string };
};

const statePath = resolve(process.argv[2] ?? '');
const target = resolve(process.argv[3] ?? '');
const allowed = new Set([
  'qa-ingestion-admin.ts',
  'qa-sp-cache-compatibility.ts',
  'qa-sp-api.ts',
  'qa-sp-browser.ts',
  'qa-reimport.ts',
  'qa-sp-mcp.ts',
]);
assert.ok(allowed.has(target.split('/').pop() ?? ''), 'Runner only permits reviewed SP acceptance QA CLIs.');
const state = JSON.parse(readFileSync(statePath, 'utf8')) as QaState;
assert.match(state.project, /^curriculos-abertos-clean-[a-z0-9-]+$/);
assert.ok(state.sp_acceptance?.base_manifest_sha256&&state.sp_acceptance.overlay_manifest_sha256,'SP runner requires the immutable receipt-overlay installation proof from qa-sp-prepare.');
assert.equal(new URL(state.base_url).hostname, 'localhost');
assert.ok(Number.isInteger(state.database_port) && state.database_port > 0);
const integrationStatePath=resolve('var/qa-clean-state.json');
const integrationState=existsSync(integrationStatePath)?JSON.parse(readFileSync(integrationStatePath,'utf8')) as QaState:state;
assert.match(integrationState.project,/^curriculos-abertos-clean-[a-z0-9-]+$/);
const values = new Map<string, string>();
for (const line of readFileSync(state.env_file, 'utf8').split(/\r?\n/).filter(Boolean)) {
  const split = line.indexOf('=');
  assert.ok(split > 0, 'Malformed isolated QA environment file.');
  values.set(line.slice(0, split), line.slice(split + 1));
}
for (const [key, value] of values) process.env[key] = value;
const username = values.get('POSTGRES_USER') ?? 'curriculos_qa';
const password = values.get('POSTGRES_PASSWORD');
assert.ok(password, 'Isolated QA password is required.');
const database = new URL(`postgresql://${encodeURIComponent(username)}@127.0.0.1:${state.database_port}/curriculos_qa`);
database.password = password;
process.env.DATABASE_URL = database.toString();
process.env.QA_STATE_PATH = statePath;
process.env.QA_COMPOSE_PROJECT = state.project;
process.env.QA_RETAIN_EXISTING_PROJECTS = [...new Set([state.project,integrationState.project])].sort().join(',');
process.env.TEST_BASE_URL = state.base_url;
process.env.VERIFY_URL = state.base_url;
process.env.CANDIDATE_RECONCILIATION_ROOT = 'var/candidate-reconciliation';

const args = process.argv.slice(4);
process.argv = [process.argv[0], target, ...args];
await import(target);
