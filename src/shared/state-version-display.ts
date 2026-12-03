import type { LinkedState } from '@/domain/state-versions';

export const stateVersionLabels = {
  base: 'Somente código-base',
  both: 'Código-base e adaptação',
  variant: 'Somente adaptação',
  related: 'Outro vínculo com a BNCC',
  absent: 'Sem registro localizado',
};

export type StateVersionCategory = keyof typeof stateVersionLabels;

export function stateVersionCategory(state?: LinkedState): StateVersionCategory {
  if (state?.base.length) return state.variants.length ? 'both' : 'base';
  if (state?.variants.length) return 'variant';
  return state?.related.length ? 'related' : 'absent';
}
