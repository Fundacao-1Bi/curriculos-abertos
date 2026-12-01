-- Documentary references are separate from parent_id and relation_members.
CREATE INDEX IF NOT EXISTS items_documentary_context_idx
 ON public.items (publication_id, source_id, (payload->>'context_for_item_id'))
 WHERE kind = 'secao_normativa' AND payload ? 'context_for_item_id';
