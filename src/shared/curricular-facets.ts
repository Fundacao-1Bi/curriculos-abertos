export type FacetField = 'component' | 'area' | 'age_group' | 'year';
type NamedField = Exclude<FacetField, 'year'>;
type FacetPrefix = 'componente' | 'campo' | 'area' | 'faixa';

export interface FacetChoice {
  value: string;
  label: string;
  aliases: string[];
}

export interface FacetPosition {
  uf: string;
  stage: string;
  curriculum: string;
  edition: string | null;
  component: string | null;
  area: string | null;
  age_group: string | null;
  age_label: string | null;
  years: number[] | null;
}

type FacetContext = Pick<FacetPosition, 'uf' | 'stage' | 'curriculum' | 'edition'> & {
  values: Record<FacetField, string[]>;
};

export interface FacetOptions {
  choices: Record<FacetField, FacetChoice[]>;
  contexts: FacetContext[];
}

export interface FacetScope {
  stage?: string;
  ufs?: string[];
  curriculum?: string;
  curricula?: Record<string, string>;
  edition?: string;
  editions?: Record<string, string>;
}

interface VocabularyEntry {
  label: string;
  /** Accepted spellings in the source. These are included in the filter. */
  spellings?: string[];
  /** Search terms for discovery. They do not extend the source filter. */
  aliases?: string[];
}

const vocabulary: Record<FacetPrefix, readonly VocabularyEntry[]> = {
  componente: [
    { label: 'Língua Portuguesa', aliases: ['português', 'LP'] },
    { label: 'Língua Inglesa', aliases: ['inglês'] },
    { label: 'Língua Espanhola', aliases: ['espanhol'] },
    { label: 'Educação Física' },
    { label: 'Educação Digital' },
    { label: 'Educação Digital Escolar' },
    { label: 'Língua Estrangeira' },
    { label: 'Ensino Religioso' },
    { label: 'Ciências da Natureza' },
  ],
  campo: [
    { label: 'O eu, o outro e o nós' },
    { label: 'Corpo, gestos e movimentos', spellings: ['Corpo, gesto e movimento'] },
    { label: 'Traços, sons, cores e formas', spellings: ['Traços, sons, formas e cores'] },
    { label: 'Escuta, fala, pensamento e imaginação' },
    { label: 'Espaços, tempos, quantidades, relações e transformações' },
    { label: 'Espaços, tempos, quantidades' },
    { label: 'Espaço, tempo, quantidades' },
  ],
  area: [
    { label: 'Ciências da Natureza e suas Tecnologias' },
    { label: 'Ciências Humanas e Sociais Aplicadas' },
    { label: 'Linguagens e suas Tecnologias' },
    { label: 'Matemática e suas Tecnologias' },
    { label: 'Ciências da Natureza' },
    { label: 'Ciências Humanas' },
  ],
  faixa: [
    { label: 'Bebês' },
    { label: 'Crianças bem pequenas' },
    { label: 'Crianças pequenas' },
  ],
};

export function facetSlug(value: string): string {
  return value.normalize('NFD').replace(/\p{Diacritic}/gu, '').toLowerCase()
    .replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
}

export function canonicalFacetValue(value: string, field?: NamedField) {
  const match = /^(componente|campo|area|faixa):([a-z0-9]+(?:-[a-z0-9]+)*)$/.exec(value);
  if (!match) return null;
  const prefix = match[1] as FacetPrefix;
  if (field === 'component' && prefix !== 'componente' && prefix !== 'campo') return null;
  if (field === 'area' && prefix !== 'area') return null;
  if (field === 'age_group' && prefix !== 'faixa') return null;
  return { prefix, slug: match[2] };
}

/** Source headings that explicitly name an age group. No age interval is inferred. */
export const namedAgeGroups = vocabulary.faixa.map(entry => facetSlug(entry.label));
const experienceFieldSlugs = new Set(vocabulary.campo.flatMap(entry => [entry.label, ...(entry.spellings ?? [])].map(facetSlug)));

export function isExperienceFieldSlug(slug: string): boolean {
  return experienceFieldSlugs.has(slug);
}

function prefixFor(field: NamedField, stage: string, slug: string): FacetPrefix {
  if (field === 'area') return 'area';
  if (field === 'age_group') return 'faixa';
  return stage === 'EI' && isExperienceFieldSlug(slug) ? 'campo' : 'componente';
}

export function ageFacetPattern(slug: string): string {
  return `^(grupo-[0-9]+-)?${slug}($|-([0-9]+|zero|de)(-|$))`;
}

export function sourceFacetSlugs(prefix: FacetPrefix, slug: string): string[] {
  const entry = vocabulary[prefix].find(entry => facetSlug(entry.label) === slug);
  return [slug, ...(entry?.spellings ?? []).map(facetSlug)];
}

function rawChoice(field: NamedField, stage: string, raw: string): FacetChoice | null {
  const slug = facetSlug(raw);
  if (!slug) return null;
  const prefix = prefixFor(field, stage, slug);
  const entry = vocabulary[prefix].find(entry => {
    const key = facetSlug(entry.label);
    if (key === slug || entry.spellings?.some(value => facetSlug(value) === slug)) return true;
    return prefix === 'faixa' && new RegExp(ageFacetPattern(key)).test(slug);
  });
  const label = entry?.label ?? (raw === raw.toLocaleUpperCase('pt-BR')
    ? raw.charAt(0) + raw.slice(1).toLocaleLowerCase('pt-BR')
    : raw);
  return { value: `${prefix}:${entry ? facetSlug(entry.label) : slug}`, label, aliases: [raw, ...(entry?.aliases ?? [])] };
}

export function facetValueMatches(field: NamedField, raw: string, value: string, stage = ''): boolean {
  if (!canonicalFacetValue(value, field)) return value === raw;
  return rawChoice(field, stage, raw)?.value === value;
}

export function facetLabel(field: FacetField, value: string, options?: FacetOptions): string {
  const choice = options?.choices[field].find(choice => choice.value === value);
  if (choice) return choice.label;
  if (field === 'year') {
    const [from, to] = value.split('-').map(Number);
    return from > 0 ? to ? `${from}º ao ${to}º ano` : `${from}º ano` : value;
  }
  const canonical = canonicalFacetValue(value, field);
  if (!canonical) return value;
  const { prefix, slug } = canonical;
  const label = vocabulary[prefix].find(entry => facetSlug(entry.label) === slug)?.label;
  return label ?? slug.charAt(0).toUpperCase() + slug.slice(1).replaceAll('-', ' ');
}

const fields = ['component', 'area', 'age_group', 'year'] as const;

export function buildFacetOptions(positions: FacetPosition[]): FacetOptions {
  const choices = Object.fromEntries(fields.map(field => [field, new Map<string, FacetChoice>()])) as Record<FacetField, Map<string, FacetChoice>>;
  const contexts = new Map<string, FacetContext>();
  for (const { uf, stage, curriculum, edition, component, area, age_group, age_label, years } of positions) {
    const key = JSON.stringify([uf, stage, curriculum, edition]);
    const context = contexts.get(key) ?? { uf, stage, curriculum, edition, values: { component: [], area: [], age_group: [], year: [] } };
    contexts.set(key, context);
    const values = {
      component: component ? [rawChoice('component', stage, component)] : [],
      area: area ? [rawChoice('area', stage, area)] : [],
      age_group: [age_group, age_label].filter((value): value is string => Boolean(value)).map(value => rawChoice('age_group', stage, value)),
      year: (Array.isArray(years) ? years : []).map(value => Number(value))
        .filter(value => Number.isInteger(value) && value >= 1 && value <= 12)
        .map(value => ({ value: String(value), label: stage === 'EM' ? `${value}ª série` : `${value}º ano`, aliases: [] })),
    };
    for (const field of fields) {
      for (const value of values[field]) {
        if (!value) continue;
        if (!context.values[field].includes(value.value)) context.values[field].push(value.value);
        const existing = choices[field].get(value.value);
        if (existing) {
          existing.aliases = [...new Set([...existing.aliases, ...value.aliases])];
        } else {
          choices[field].set(value.value, value);
        }
      }
    }
  }
  const ordered = Object.fromEntries(fields.map(field => [
    field,
    [...choices[field].values()].sort((a, b) => a.label.localeCompare(b.label, 'pt-BR', { numeric: true })),
  ])) as Record<FacetField, FacetChoice[]>;
  return { choices: ordered, contexts: [...contexts.values()] };
}

export function choicesInScope(options: FacetOptions, field: FacetField, scope: FacetScope): FacetChoice[] {
  const available = new Set(options.contexts
    .filter(context => (!scope.stage || scope.stage === context.stage)
      && (!scope.ufs?.length || scope.ufs.includes(context.uf))
      && (!scope.curriculum || scope.curriculum === context.curriculum)
      && (!scope.curricula?.[context.uf] || scope.curricula[context.uf] === context.curriculum)
      && (!scope.edition || scope.edition === context.edition)
      && (!scope.editions?.[context.uf] || scope.editions[context.uf] === context.edition))
    .flatMap(context => context.values[field]));
  return options.choices[field].filter(choice => available.has(choice.value)).map(choice => field === 'year'
    ? { ...choice, label: scope.stage === 'EM' ? `${choice.value}ª série` : `${choice.value}º ano` }
    : choice);
}

/** Used for exact query interpretation. Ambiguous aliases leave the query untouched. */
export function findFacetOption(options: FacetOptions, field: NamedField, term: string, scope: FacetScope = {}): FacetChoice | undefined {
  const slug = facetSlug(term);
  if (!slug) return undefined;
  const matches = choicesInScope(options, field, scope)
    .filter(choice => [choice.label, ...choice.aliases].some(label => facetSlug(label) === slug));
  return matches.length === 1 ? matches[0] : undefined;
}

export function searchFacetChoices(choices: FacetChoice[], text: string): FacetChoice[] {
  const needle = facetSlug(text);
  if (!needle) return choices;
  return choices.filter(choice => [choice.label, ...choice.aliases].some(label => facetSlug(label).includes(needle)));
}
