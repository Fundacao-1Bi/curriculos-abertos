-- Allow the one-time index build to scan existing publications.
SET LOCAL statement_timeout = '5min';

-- The catalogue groups by source, kind and the distinct stages on an item.
-- Keep the expensive JSON checks on the write path, including future revisions.
CREATE FUNCTION public.curriculum_catalogue_stages(positions jsonb)
RETURNS text[] LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
 SELECT array_remove(ARRAY[
  CASE WHEN positions @> '[{"stage":"EI"}]'::jsonb THEN 'EI' END,
  CASE WHEN positions @> '[{"stage":"EF"}]'::jsonb THEN 'EF' END,
  CASE WHEN positions @> '[{"stage":"EM"}]'::jsonb THEN 'EM' END
 ], NULL)
$$;

CREATE FUNCTION public.curriculum_catalogue_eligible(source_id text, item_text text, evidence jsonb, payload jsonb)
RETURNS boolean LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
 SELECT length(trim(item_text))>0
  AND coalesce(payload->>'synthetic','false')<>'true'
  AND coalesce(payload->>'is_fixture','false')<>'true'
  AND coalesce(payload->>'publication_status','') NOT IN ('rejected','withdrawn')
  AND coalesce(payload->>'technical_validation_status','') NOT IN ('invalid','failed','rejected')
  AND (payload->>'extraction_revision' IS DISTINCT FROM 'catalogo-estadual-v1' OR
       (jsonb_typeof(payload->'paginas_pdf')='array' AND payload->'paginas_pdf'<>'[]'::jsonb))
  AND EXISTS (
   SELECT 1 FROM jsonb_array_elements(evidence) AS entry(locator)
   WHERE entry.locator->>'source_id'=source_id
    AND length(trim(coalesce(entry.locator->>'excerpt','')))>0
    AND (coalesce(entry.locator->>'page','') ~ '^[1-9][0-9]*$'
         OR length(trim(coalesce(entry.locator->>'section','')))>0)
  )
$$;

CREATE INDEX items_catalogue_learning_counts_idx ON public.items
 (publication_id, uf, kind, source_id, public.curriculum_catalogue_stages(positions))
 WHERE public.curriculum_catalogue_eligible(source_id,text,evidence,payload);
