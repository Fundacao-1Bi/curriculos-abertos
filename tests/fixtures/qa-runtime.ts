import { cpSync, symlinkSync } from 'node:fs';
import { join } from 'node:path';

// release-check imports the UF catalog, including when the QA uses only sourceTreeHash.
export const qaRuntimeFiles = ['package.json', 'src/shared/contracts.ts'] as const;

export function copyQaRuntime(project: string, root: string): void {
  cpSync(join(project, 'scripts'), join(root, 'scripts'), { recursive: true });
  for (const path of qaRuntimeFiles) cpSync(join(project, path), join(root, path));
  symlinkSync(join(project, 'node_modules'), join(root, 'node_modules'), 'dir');
}
