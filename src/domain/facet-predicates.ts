import {
  ageFacetPattern, canonicalFacetValue, isExperienceFieldSlug, namedAgeGroups, sourceFacetSlugs,
} from '../shared/curricular-facets';
import { normalize } from './normalize';

type Bind = (value: unknown) => string;
type PositionField = 'component' | 'area' | 'age_group';

function slugSql(expression: string): string {
  return `trim(both '-' from regexp_replace(lower(unaccent(coalesce(${expression},''))),'[^a-z0-9]+','-','g'))`;
}

export function componentCondition(value: string, bind: Bind, sourcePosition?: string): string {
  const canonical = canonicalFacetValue(value, 'component');
  if (!canonical) {
    const term = bind(normalize(value));
    if (sourcePosition) return `lower(unaccent(${sourcePosition}))=${term}`;
    return `(lower(unaccent(coalesce(p->>'component','')))=${term} OR lower(unaccent(coalesce(p->>'area','')))=${term})`;
  }
  const { prefix, slug } = canonical;
  const match = `${slugSql(sourcePosition ?? "p->>'component'")}=ANY(${bind(sourceFacetSlugs(prefix, slug))}::text[])`;
  if (prefix === 'componente' && !isExperienceFieldSlug(slug)) return match;
  const atStage = prefix === 'campo'
    ? (sourcePosition ? "sx.payload->'stages' ? 'EI'" : "p->>'stage'='EI'")
    : (sourcePosition ? "sx.payload->'stages' ?| ARRAY['EF','EM']" : "p->>'stage' IN ('EF','EM')");
  return `(${atStage} AND ${match})`;
}

export function namedFacetCondition(field: Exclude<PositionField, 'component'>, value: string, bind: Bind, includeUnknown = false): string {
  const canonical = canonicalFacetValue(value, field);
  if (field === 'area') {
    return canonical
      ? `${slugSql("p->>'area'")}=${bind(canonical.slug)}`
      : `lower(unaccent(coalesce(p->>'area','')))=${bind(normalize(value))}`;
  }
  const group = "btrim(regexp_replace(lower(unaccent(coalesce(p->>'age_group',''))),'[[:space:]]+',' ','g'))";
  const label = "btrim(regexp_replace(lower(unaccent(coalesce(p->>'age_label',''))),'[[:space:]]+',' ','g'))";
  let match: string;
  if (canonical) {
    const pattern = namedAgeGroups.includes(canonical.slug);
    const term = bind(pattern ? ageFacetPattern(canonical.slug) : canonical.slug);
    const operator = pattern ? '~' : '=';
    match = `(${slugSql("p->>'age_group'")}${operator}${term} OR ${slugSql("p->>'age_label'")}${operator}${term})`;
  } else {
    const term = bind(normalize(value));
    match = `(${group}=${term} OR ${label}=${term})`;
  }
  return includeUnknown ? `(${match} OR (${group}='' AND ${label}=''))` : match;
}
