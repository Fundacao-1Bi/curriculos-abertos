"""Strict in-memory union of independently prepared source receipt scopes.

This does not read artifacts, authenticate claims, merge coverage metadata, write
receipts, compose a national candidate, or approve any source. A caller must
first verify each input and must separately assemble and validate all metadata
and acquire the executor lease and resource claim before writing anything.
"""
from __future__ import annotations

import copy
import re

import distribution


def _same(a, b):
    return distribution.canonical(a) == distribution.canonical(b)


def combine_receipt_scopes(scopes):
    """Union records for distinct targets on exactly the same base and BR context.

    Each input is a dict with artifact_sha256, metadata, items and relations.
    Conflicts and unrepresentable cross-source relations fail closed. Hashes are
    supplied identities, not evidence that the caller verified artifact bytes.
    """
    if not isinstance(scopes, list) or not scopes:
        raise ValueError('receipt scopes required')
    base = None
    context_ids = None
    context_sources = None
    context_items = None
    target_sources = {}
    target_items = {}
    relations = {}
    artifact_hashes = set()
    for scope in scopes:
        if not isinstance(scope, dict) or not re.fullmatch(r'[a-f0-9]{64}', scope.get('artifact_sha256', '')):
            raise ValueError('receipt identity hash required')
        artifact_hash = scope['artifact_sha256']
        if artifact_hash in artifact_hashes:
            raise ValueError('duplicate receipt identity')
        artifact_hashes.add(artifact_hash)
        meta, items, rels = scope.get('metadata'), scope.get('items'), scope.get('relations')
        if not isinstance(meta, dict) or meta.get('publication_kind') != 'source_update_receipt' or not isinstance(items, list) or not isinstance(rels, list):
            raise ValueError('invalid receipt scope')
        current_base = (meta.get('base_publication'), meta.get('base_publication_sha256'), meta.get('base_artifact_sha256'))
        if (not isinstance(current_base[0], str) or not current_base[0]
                or any(not isinstance(x, str) or not re.fullmatch(r'[a-f0-9]{64}', x) for x in current_base[1:])):
            raise ValueError('base binding missing')
        if base is None:
            base = current_base
        elif base != current_base:
            raise ValueError('different immutable bases')
        targets, contexts, sources = meta.get('target_source_ids'), meta.get('context_source_ids'), meta.get('sources')
        if (not isinstance(targets, list) or not targets or any(not isinstance(x, str) or not x for x in targets)
                or len(set(targets)) != len(targets) or not isinstance(contexts, list)
                or any(not isinstance(x, str) or not x for x in contexts) or len(set(contexts)) != len(contexts)
                or not isinstance(sources, list) or set(targets) & set(contexts)):
            raise ValueError('invalid source inventory')
        source_map = {}
        for source in sources:
            if not isinstance(source, dict) or not isinstance(source.get('id'), str) or not source['id'] or source['id'] in source_map:
                raise ValueError('duplicate or invalid source')
            source_map[source['id']] = source
        if set(source_map) != set(targets) | set(contexts) or any(source_map[x].get('uf') != 'BR' for x in contexts) or any(source_map[x].get('uf') == 'BR' for x in targets):
            raise ValueError('source inventory differs from scope')
        if set(targets) & set(target_sources):
            raise ValueError('overlapping target sources')
        current_context_sources = {x: source_map[x] for x in contexts}
        if context_ids is None:
            context_ids = set(contexts)
            context_sources = current_context_sources
        elif context_ids != set(contexts) or not _same(context_sources, current_context_sources):
            raise ValueError('national source context differs')
        target_sources.update({x: source_map[x] for x in targets})
        current_context_items = {}
        local_items = {}
        for item in items:
            if not isinstance(item, dict) or not isinstance(item.get('id'), str) or not item['id'] or item.get('source_id') not in source_map:
                raise ValueError('invalid item scope')
            if item['id'] in current_context_items or item['id'] in local_items:
                raise ValueError('duplicate item in receipt')
            (current_context_items if item['source_id'] in contexts else local_items)[item['id']] = item
        if not current_context_items or any(not any(i['source_id'] == target for i in local_items.values()) for target in targets):
            raise ValueError('empty target or national context')
        if context_items is None:
            context_items = current_context_items
        elif not _same(context_items, current_context_items):
            raise ValueError('national item context differs')
        if set(local_items) & (set(target_items) | set(current_context_items)):
            raise ValueError('item identity collision')
        target_items.update(local_items)
        available = {**current_context_items, **local_items}
        seen = set()
        for relation in rels:
            if not isinstance(relation, dict) or not isinstance(relation.get('id'), str) or not relation['id'] or relation['id'] in seen:
                raise ValueError('duplicate or invalid relation')
            seen.add(relation['id'])
            members = relation.get('members')
            if not isinstance(members, list) or not members or any(not isinstance(m, dict) or m.get('item_id') not in available for m in members):
                raise ValueError('relation outside receipt scope')
            if not any(available[m['item_id']]['source_id'] in targets for m in members):
                raise ValueError('relation does not touch target')
            previous = relations.get(relation['id'])
            if previous is not None and not _same(previous, relation):
                raise ValueError('conflicting relation payloads')
            relations[relation['id']] = relation
    # A collision can also be introduced by a later target against a prior BR ID.
    if set(target_items) & set(context_items):
        raise ValueError('target collides with national item')
    return copy.deepcopy({'base_publication': base[0], 'base_publication_sha256': base[1],
                          'base_artifact_sha256': base[2], 'input_artifact_sha256': sorted(artifact_hashes),
                          'target_source_ids': sorted(target_sources), 'context_source_ids': sorted(context_ids),
                          'sources': [*sorted(context_sources.values(), key=lambda s: s['id']), *sorted(target_sources.values(), key=lambda s: s['id'])],
                          'items': [*sorted(context_items.values(), key=lambda i: i['id']), *sorted(target_items.values(), key=lambda i: i['id'])],
                          'relations': sorted(relations.values(), key=lambda r: r['id'])})
