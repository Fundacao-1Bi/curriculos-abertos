/** Real MCP Streamable HTTP and stdio interoperability checks for one SP publication. */
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { mkdir, readFile } from 'node:fs/promises';
import { resolve } from 'node:path';
import { pool } from '../src/db/client';
import { loadCleanState } from './qa-production';
import { spAcceptanceRunScope, withQaRun } from './qa-executor';

const main = async () => withQaRun({
  kind: 'sp-mcp',
  purpose: 'Real HTTP and stdio MCP/API parity for SP EI, EF, EM and exact source inventory on one immutable local publication',
  requiresDocker: true,
  project: process.env.QA_COMPOSE_PROJECT,
  ...spAcceptanceRunScope(),
}, async (qa) => {
  const state = loadCleanState();
  const publication = process.env.TEST_PUBLICATION || state.publication;
  const base = process.env.TEST_BASE_URL || state.base_url;
  await qa.assertQaDatabase((statement) => pool.query(statement), state.project, base);
  const row = (await pool.query('SELECT id,sha256 FROM publications WHERE id=$1', [publication])).rows[0];
  assert(row, 'Pinned MCP SP publication must exist in the isolated QA database.');
  const reportPath = resolve('docs/evidence', `mcp-sp-${qa.record.id}.json`);
  qa.reserve({ stage: 'sp-mcp-http-stdio', required_free_bytes: 512 * 1024 ** 2, reserve_bytes: 256 * 1024 ** 2 });
  const resource = qa.registerResource({ kind: 'file', id: reportPath, path: reportPath, owned: true, disposition: 'retain', metadata: { purpose: 'real MCP HTTP and stdio parity report' } });
  qa.setInputs({ publication, publication_sha256: row.sha256, http: true, stdio: true, scope: 'SP/EI/EF/EM' });
  await mkdir('docs/evidence', { recursive: true });
  const env = {
    ...process.env,
    TEST_BASE_URL: base,
    TEST_PUBLICATION: publication,
    QA_SP_SCOPE_ONLY: 'true',
    QA_MCP_REPORT_FILE: reportPath,
  };
  const result = await new Promise<{ code: number | null; stderr: string }>((done, reject) => {
    const child = spawn(process.execPath, ['--import', 'tsx', 'scripts/mcp-verify.ts', '--stdio'], { env, stdio: ['ignore', 'ignore', 'pipe'] });
    let stderr = '';
    child.stderr.on('data', (chunk: Buffer) => { stderr = (stderr + chunk.toString()).slice(-12000); });
    child.once('error', reject);
    child.once('close', (code) => done({ code, stderr }));
  });
  assert.equal(result.code, 0, `MCP HTTP/stdio failed; inspect the unique evidence JSON. ${result.stderr.replace(/postgres(?:ql)?:\/\/[^\s"'`]+/gi, '[private database]')}`);
  const report = JSON.parse(await readFile(reportPath, 'utf8')) as { success: boolean; results: { transport: string; publication: string; success?: boolean }[] };
  qa.markResource(resource, 'created');
  assert.equal(report.success, true);
  assert.deepEqual(report.results.map((entry) => entry.transport).sort(), ['http', 'stdio']);
  assert(report.results.every((entry) => entry.success === true && entry.publication === publication));
  qa.recordReport('sp-mcp-http-stdio', { publication, publication_sha256: row.sha256, result: report });
  console.log(JSON.stringify({ publication, publication_sha256: row.sha256, report_path: reportPath, transports: report.results.map((entry) => entry.transport), success: true }));
});

await main().finally(() => pool.end());
