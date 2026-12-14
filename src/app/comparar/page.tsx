import { noIndex } from '@/shared/seo';
import { compareAligned } from '@/domain/aligned-comparison';
import { listFacetOptions } from '@/domain/facet-options';
import { listCurricula, resolvePublication } from '@/domain/service';
import { facetLabel, type FacetField } from '@/shared/curricular-facets';
import { UFS, type Query, type Source, type UF } from '@/shared/contracts';
import { captureInput, Heading, label, Notice, Publication, queryFrom, type SearchParams } from '@/components/view';
import { CompareControls, type CurriculumOption } from '@/components/compare-controls';
import { ComparisonResults } from './comparison-results';

export const dynamic = 'force-dynamic';
export const metadata = { title: 'Comparar currículos', robots: noIndex };

const slots = [1, 2, 3];

function stateMap(query: Query, key: 'edition' | 'curriculum') {
  const values: Partial<Record<UF, string>> = {};
  for (const slot of slots) {
    const uf = query['uf' + slot];
    const value = query[key + slot];
    if (typeof uf === 'string' && Object.hasOwn(UFS, uf) && typeof value === 'string' && value) {
      values[uf as UF] = value;
    }
  }
  return values;
}

export default async function Compare({ searchParams }: { searchParams: SearchParams }) {
  const query = await queryFrom(searchParams);
  const publication = await resolvePublication(query.publication);
  const fixed: Query = { ...query, publication, limit: query.limit ?? 10 };
  const allUfs = slots.flatMap(slot => typeof fixed['uf' + slot] === 'string' ? [fixed['uf' + slot] as string] : []);
  const ufs = Array.from(new Set(allUfs)).filter((uf): uf is UF => Object.hasOwn(UFS, uf));
  const invalidSelection = allUfs.length !== ufs.length;
  const curricula = stateMap(fixed, 'curriculum');
  const editions = stateMap(fixed, 'edition');

  const [catalogue, options, attempt] = await Promise.all([
    listCurricula({ publication }),
    listFacetOptions(publication),
    ufs.length >= 2 && !invalidSelection ? captureInput(compareAligned({
      ...fixed,
      ufs,
      curricula,
      editions,
      presence: typeof fixed.presence === 'string' ? fixed.presence : undefined,
      group: typeof fixed.group === 'string' ? fixed.group : undefined,
      localPage: fixed.localPage === undefined ? undefined : Number(fixed.localPage),
    })) : null,
  ]);

  const curriculumOptions: CurriculumOption[] = catalogue.data.filter(item => Object.hasOwn(UFS, item.uf))
    .map(item => ({
      id: String(item.id), uf: String(item.uf), title: String(item.title),
      stages: item.stages,
      editions: (item.sources as Source[]).flatMap(source => source.edition ? [{ value: source.edition, stages: source.stages }] : []),
    }));
  const filterFields = ['q', 'stage', 'component', 'area', 'year', 'age_group', 'age_months', 'include_unknown_positions', 'edition', 'national_id', 'limit'];
  const selectionFields = slots.flatMap(slot => ['uf' + slot, 'curriculum' + slot, 'edition' + slot]);
  const controlKey = JSON.stringify([publication, ...[...selectionFields, ...filterFields].map(key => fixed[key] ?? '')]);
  const facets: { field: FacetField; label: string }[] = [
    { field: 'component', label: fixed.stage === 'EI' ? 'Campo de experiência' : 'Componente' },
    { field: 'area', label: 'Área' },
    { field: 'year', label: fixed.stage === 'EM' ? 'Série' : 'Ano' },
    { field: 'age_group', label: 'Faixa etária' },
  ];
  const scope = [
    ...(fixed.stage ? [{ label: 'Etapa', value: label(fixed.stage) }] : []),
    ...ufs.flatMap(uf => {
      const curriculum = curriculumOptions.find(option => option.uf === uf && option.id === curricula[uf]);
      const edition = editions[uf] ?? fixed.edition;
      return [
        ...(curricula[uf] ? [{ label: 'Currículo em ' + uf, value: curriculum?.title ?? 'Indisponível no recorte' }] : []),
        ...(edition ? [{ label: 'Edição em ' + uf, value: edition }] : []),
      ];
    }),
    ...facets.flatMap(({ field, label: name }) => {
      const value = fixed[field];
      if (typeof value !== 'string') return [];
      const display = field === 'year' && fixed.stage === 'EM'
        ? value.replace('-', 'ª a ') + 'ª série'
        : facetLabel(field, value, field === 'year' ? undefined : options);
      return [{ label: name, value: display }];
    }),
    ...(fixed.age_months ? [{ label: 'Idade em meses', value: fixed.age_months }] : []),
    ...(fixed.q ? [{ label: 'Busca', value: fixed.q }] : []),
    ...(fixed.include_unknown_positions === true || fixed.include_unknown_positions === 'true'
      ? [{ label: 'Posições', value: 'Inclui registros sem ano ou faixa' }] : []),
  ];

  return <>
    <Heading title="Comparar currículos">
      <p>Escolha duas ou três unidades federativas (UFs) para explorar os vínculos com a BNCC e ler as redações estaduais.</p>
    </Heading>
    <CompareControls key={controlKey} query={fixed} publication={publication} curricula={curriculumOptions} options={options} />
    {invalidSelection && <p role="alert" className="notice">Escolha UFs válidas e diferentes para comparar.</p>}
    {attempt?.error && <Notice title="Revise o recorte">{attempt.error}</Notice>}
    {attempt?.result && <ComparisonResults comparison={attempt.result} query={fixed} scope={scope} curricula={curricula} editions={editions} />}
    <Publication id={publication} />
  </>;
}
