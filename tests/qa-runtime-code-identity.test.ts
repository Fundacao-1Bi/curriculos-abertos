import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,mkdirSync,writeFileSync,symlinkSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {BARRIER_DEPENDENCIES,barrierDependencyHash,assertBarrierCodeIdentity,nodeExecutableIdentity} from '../scripts/qa-runtime-code-identity';
import {sourceTreeHash} from '../scripts/release-check';
function fixture(){const root=mkdtempSync(join(tmpdir(),'qa-code-identity-'));writeFileSync(join(root,'fixture-retention.json'),JSON.stringify({owner:'qa-runtime-code-identity unit test',purpose:'Synthetic code identity and dependency drift test',status:'retained for review',decision:'retain',review:'Review synthetic fixture before any later cleanup',resources:['scripts/a.ts','node_modules'],fixture_path:root})+'\n',{flag:'wx',mode:0o600});mkdirSync(join(root,'scripts'));writeFileSync(join(root,'scripts','a.ts'),'original');
 for(const m of BARRIER_DEPENDENCIES){mkdirSync(join(root,'node_modules',m),{recursive:true});writeFileSync(join(root,'node_modules',m,'entry.js'),'initial');}return root;}
test('changed source or installed transport dependency rejects SQL admission',()=>{
 for(const mode of ['source','dependency'] as const){const root=fixture(),source=sourceTreeHash(root),deps=barrierDependencyHash(root),node=nodeExecutableIdentity();assertBarrierCodeIdentity(root,source,deps,node.path,node.sha256);
  writeFileSync(mode==='source'?join(root,'scripts','a.ts'):join(root,'node_modules','pg','entry.js'),'changed');
  assert.throws(()=>assertBarrierCodeIdentity(root,source,deps,node.path,node.sha256),/changed before barrier SQL/);
 }
});
test('symlinked dependency is refused',()=>{const root=fixture();symlinkSync('/tmp',join(root,'node_modules','pg','linked'));assert.throws(()=>barrierDependencyHash(root),/Symlinked/);});

test('changed Node executable identity is rejected',()=>{const root=fixture(),node=nodeExecutableIdentity();assert.throws(()=>assertBarrierCodeIdentity(root,sourceTreeHash(root),barrierDependencyHash(root),node.path,'0'.repeat(64)),/Node executable changed/);});
