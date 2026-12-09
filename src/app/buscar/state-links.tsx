import Link from 'next/link';
import { url } from '@/components/view';
import { UFS, type UF } from '@/shared/contracts';
import type { LinkedState, StateVersion } from '@/domain/state-versions';
import { stateVersionCategory, stateVersionLabels, type StateVersionCategory } from '@/shared/state-version-display';
import styles from './search.module.css';

const allUfs = Object.keys(UFS) as UF[];
const categories = Object.keys(stateVersionLabels) as StateVersionCategory[];
const evidenceLabels = {
  correspondencia_documentada: 'Vínculo documentado',
  correspondencia_interpretativa: 'Vínculo por interpretação',
  candidata_pendente: 'Vínculo sugerido',
};

function RecordLink({ record, uf, publication, basis, compact = false }: {
  record: StateVersion; uf: UF; publication: string; basis: string; compact?: boolean;
}) {
  const code = record.code || 'Registro sem código';
  const evidence = record.status ? evidenceLabels[record.status] : basis;
  const stateName = UFS[uf];
  const description = compact ? `${stateName} · ${code} · ${evidence}` : `${code} · ${stateName} · ${evidence}`;
  return <Link href={url('/aprendizagens/' + encodeURIComponent(record.id), { publication })}
    title={description} aria-label={description}>{compact ? stateName : code}</Link>;
}

function VersionRow({ state, publication }: { state: LinkedState; publication: string }) {
  return <li className={styles.versionRow}>
    <span className={styles.stateName}>{UFS[state.uf]}</span>
    <div className={styles.versionLinks}>
      {state.base.map(record => <RecordLink key={record.id} uf={state.uf} record={record} publication={publication} basis="Código-base no registro estadual" />)}
      {state.variants.map(record => <RecordLink key={record.id} uf={state.uf} record={record} publication={publication} basis="Adaptação identificada pelo código estadual" />)}
      {state.related.map(record => <RecordLink key={record.id} uf={state.uf} record={record} publication={publication} basis="Outro vínculo registrado" />)}
    </div>
  </li>;
}

export function StateLinks({ linkedUfs, nationalId, nationalCode, publication }: {
  linkedUfs: LinkedState[]; nationalId: string; nationalCode: string; publication: string;
}) {
  const byUf = new Map(linkedUfs.map(state => [state.uf, state]));
  const groups = categories.map(category => ({
    category, states: allUfs.filter(uf => stateVersionCategory(byUf.get(uf)) === category),
  })).filter(group => group.states.length);
  const present = linkedUfs.filter(state => state.base.length || state.variants.length).length;

  return <details className={styles.coverage}>
    <summary>
      <span className={styles.meter} aria-hidden="true">{groups.map(({ category, states }) =>
        <span key={category} className={styles[category]} style={{ width: `${100 * states.length / allUfs.length}%` }} />
      )}</span>
      <span>Base ou adaptação em <strong>{present} de {allUfs.length} unidades federativas</strong><span className="sr-only"> para {nationalCode}</span></span>
    </summary>
    <div className={styles.states}>
      {groups.map(({ category, states }) => <section key={category}>
        <h4><span className={`${styles.swatch} ${styles[category]}`} aria-hidden="true" />
          {stateVersionLabels[category]} ({states.length})</h4>
        <ul>{states.map(uf => {
          const state = byUf.get(uf);
          if (!state) return <li key={uf}><span className={styles.stateName}>{UFS[uf]}</span></li>;
          if (category === 'base' && state.base.length === 1 && !state.related.length) {
            return <li key={uf}><RecordLink uf={uf} record={state.base[0]} publication={publication}
              basis="Código-base no registro estadual" compact /></li>;
          }
          return <VersionRow key={uf} state={state} publication={publication} />;
        })}</ul>
        {category === 'absent' && <p>Esta edição não identificou a base nem uma adaptação nessas UFs.</p>}
      </section>)}
      <p>As adaptações são identificadas por um código derivado da BNCC ou por um vínculo de adaptação registrado. O código-base também pode ter redação estadual.</p>
      <Link href={url('/panorama/' + encodeURIComponent(nationalId), { publication })}>Comparar textos e consultar fontes de {nationalCode}</Link>
    </div>
  </details>;
}
