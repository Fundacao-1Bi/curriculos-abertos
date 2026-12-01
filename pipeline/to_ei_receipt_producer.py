"""Prepare a reviewed TO-EI source-update payload without writing an artifact.

The payload can be submitted to a guarded receipt writer only after its caller
acquires the workspace lease and binds all inputs, code, outputs and budget.
It is deliberately not an alternative CLI or a national composition path.
"""
from __future__ import annotations
import copy
import hashlib
import json
from pathlib import Path

from to_ei_delta_apply import BASE, BASE_SHA, SOURCE
from to_ei_receipt_scope import DELTA_SHA, prepare_reviewed_to
from receipt_producer_fingerprint import guarded_producer_fingerprint
from receipt_resource_plan import plan_receipt_resources
from receipt_guarded_writer import write_claimed_receipt

BASE_PATH = 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
DRAFT_PATH = 'var/jobs/to-ei-position-binding-20261105/unbound-sample-drafts-with-position.json'
DRAFT_SHA = 'e640390190b627ba9bd48396680774062d6739db7f8b669d4f415f0901cdae18'
PDF_SHA = '42b3e65fce43bf993518bb6e0426d90ab8069c5ec319906b1ffcdbc87d35d3bc'
PENDING = 'Source changed: whole-document reconciliation must be revalidated against this receipt.'
_CODE_PATHS = ('pipeline/to_ei_receipt_producer.py', 'pipeline/to_ei_receipt_scope.py',
               'pipeline/to_ei_delta_apply.py')
_MODULE_ROOT = Path(__file__).resolve().parent.parent


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _code_hashes(root):
    return {name:_sha((root/name).read_bytes()) for name in _CODE_PATHS}


_LOADED_CODE_HASHES = _code_hashes(_MODULE_ROOT)


def _bound_samples(drafts, items, source, target_source):
    if not isinstance(drafts,list) or not drafts: raise ValueError('sample drafts missing')
    by_id={i['id']:i for i in items if i.get('source_id')==target_source}
    if len(by_id)!=sum(i.get('source_id')==target_source for i in items): raise ValueError('duplicate target item')
    result=[]; keys=set()
    for draft in drafts:
        if not isinstance(draft,dict): raise ValueError('invalid sample')
        item=by_id.get(draft.get('item_id'))
        if item is None: raise ValueError('sample item missing')
        page=draft.get('page'); positions=item.get('positions',[])
        if (draft.get('source_id')!=target_source or draft.get('uf')!=item.get('uf')
            or draft.get('artifact_sha256')!=source.get('sha256')
            or type(page) is not int or page<1 or type(draft.get('literal_text_in_page')) is not bool
            or 'code' not in draft or draft['code']!=item.get('code')
            or draft.get('text_sha256')!=_sha(item['text'].encode('utf-8'))
            or draft.get('positions')!=positions or draft.get('evidence')!=item.get('evidence')
            or not any(p.get('stage')==draft.get('stage') and (p.get('component') or p.get('area'))==draft.get('component') for p in positions)
            or not any(e.get('source_id')==target_source and type(e.get('page')) is int and e['page']==page for e in item.get('evidence',[]))
            or not isinstance(draft.get('position_attestation'),dict)):
            raise ValueError('sample binding mismatch')
        key=(draft.get('uf'),draft.get('stage'),draft.get('component'),draft.get('item_id'))
        if key in keys:raise ValueError('duplicate sample')
        keys.add(key);result.append(copy.deepcopy(draft))
    return result


def build_metadata(manifest, scoped, drafts, *, base_sha, base_path, target_source,
                   created_at, guarded_fingerprint, provenance):
    """Construct conservative metadata from a previously authenticated scope.

    `scoped` must be the result of prepare_scope against `manifest`; external
    callers must authenticate the base, proofs and producer themselves. Only
    sample binding is checked here: literal/position attestation requires the
    separate progressive gate. No whole-source readiness is inferred.
    """
    if (manifest.get('id')!=scoped.get('base_publication',manifest.get('id'))
        or scoped.get('base_manifest_sha256')!=base_sha or not created_at
        or not isinstance(guarded_fingerprint,dict)
        or not isinstance(provenance,dict)):
        raise ValueError('base or producer binding missing')
    sources=scoped['sources']; selected={s['id'] for s in sources}
    if (scoped.get('target_source_ids')!=[target_source] or target_source not in selected
        or len(selected)!=len(sources) or set(scoped.get('context_source_ids',[]))!={s['id'] for s in sources if s.get('uf')=='BR'}):
        raise ValueError('source scope mismatch')
    source=next(s for s in sources if s['id']==target_source)
    samples=_bound_samples(drafts,scoped['items'],source,target_source)
    coverage=[]
    for row in manifest.get('coverage',[]):
        # The compositor preserves rows outside the target, so inspect the
        # entire base before selecting RAW coverage: an outside source may
        # have a part whose reconciliation depends on the changed target.
        for key in ('expected_parts','processed_parts','reconciled_parts','partial_parts'):
            parts=row.get(key) or []
            if not isinstance(parts,list):raise ValueError('ambiguous coverage parts')
            if any(isinstance(p,dict) and p.get('source_id')!=target_source
                   and p.get('related_source_id')==target_source for p in parts):
                raise ValueError('related-source coverage requires separate revalidation')
        ids=row.get('source_ids')
        if not isinstance(ids,list) or not ids:continue
        if set(ids).issubset(selected):
            value=copy.deepcopy(row)
            if target_source in ids:
                value.update(ready=False,reconciled=False,editorial_completeness='pending_revalidation',
                             technical_verification='pending_revalidation',
                             mapping_coverage='pending_revalidation_after_source_update')
                value['pending']=list(dict.fromkeys([*(value.get('pending') or []),PENDING]))
                for key in ('reconciled_parts','partial_parts'):
                    # Source-attributed values for other selected sources remain
                    # intact; the updated source's old receipt no longer binds.
                    prior=value.get(key) or []
                    if not isinstance(prior,list) or any(not isinstance(p,dict) or not isinstance(p.get('source_id'),str) for p in prior):
                        raise ValueError('ambiguous attributed coverage parts')
                    if any(p['source_id']!=target_source and p.get('related_source_id')==target_source for p in prior):
                        raise ValueError('related-source coverage requires separate revalidation')
                    value[key]=[p for p in prior if p['source_id']!=target_source]
                    value[key+'_count']=len(value[key])
                value['whole_source_reconciliation_complete']=False
                value['whole_sources_reconciled']=[x for x in value.get('whole_sources_reconciled',[]) if x!=target_source]
                value['whole_sources_pending']=list(dict.fromkeys([*(value.get('whole_sources_pending') or []),target_source]))
                issues=value.get('reconciliation_issues') or []
                if not isinstance(issues,list) or any(not isinstance(i,dict) or not isinstance(i.get('source_id'),str) for i in issues):
                    raise ValueError('ambiguous attributed reconciliation issues')
                value['reconciliation_issues']=[i for i in issues if i['source_id']!=target_source]+[{
                    'source_id':target_source,'issues':['reviewed_delta_requires_reconciliation'],
                    'unaccounted_item_count':sum(i.get('source_id')==target_source for i in scoped['items'])}]
            coverage.append(value)
        elif target_source in ids:
            raise ValueError('target coverage depends on unselected source')
    if not any(target_source in r.get('source_ids',[]) for r in coverage):raise ValueError('target coverage missing')
    all_reports=manifest.get('source_reconciliation')
    if not isinstance(all_reports,list):raise ValueError('reconciliation reports missing')
    for report in all_reports:
        if not isinstance(report,dict):raise ValueError('invalid reconciliation report')
        dependencies=report.get('required_related_documents') or []
        if not isinstance(dependencies,list):raise ValueError('invalid reconciliation dependencies')
        if report.get('source_id')!=target_source and any(
                isinstance(dependency,dict) and dependency.get('related_source_id')==target_source
                for dependency in dependencies):
            raise ValueError('related-source reconciliation requires separate revalidation')
    reports=[copy.deepcopy(r) for r in all_reports if r.get('source_id') in selected]
    if len(reports)!=len(selected) or {r.get('source_id') for r in reports}!=selected:
        raise ValueError('reconciliation inventory mismatch')
    for report in reports:
        if report['source_id']==target_source:
            previous_report_sha=_sha(json.dumps(report,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode())
            report.update(own_source_reconciled=False,whole_source_reconciled=False,
                          actual_item_count=len([i for i in scoped['items'] if i.get('source_id')==target_source]),
                          accounted_item_count=0,unaccounted_item_count=len([i for i in scoped['items'] if i.get('source_id')==target_source]),
                          record_path=None,record_sha256=None,reconciled_parts=[],partial_parts=[],part_results=[],
                          issues=['reviewed_delta_requires_reconciliation'],
                          previous_base_report_sha256=previous_report_sha)
    keys=('schema_version','schema_path','schema_sha256','extraction_revision','mapping_revision','rights')
    if any(key not in manifest for key in keys):raise ValueError('base metadata incomplete')
    metadata={key:copy.deepcopy(manifest[key]) for key in keys}
    metadata.update(created_at=created_at,sources=copy.deepcopy(sources),coverage=coverage,
        publication_kind='source_update_receipt',base_publication=manifest['id'],
        base_publication_sha256=base_sha,base_artifact=base_path,base_artifact_sha256=base_sha,
        context_publication=manifest['id'],target_source_ids=[target_source],
        context_source_ids=copy.deepcopy(scoped['context_source_ids']),national_release_ready=False,
        coverage_statement='Atualização delimitada; recortes alterados e reconciliação integral permanecem pendentes.',
        changelog=[{'type':'reviewed_source_delta','source_id':target_source,'base_publication':manifest['id'],
                    'description':'Correção automatizada revisada; não representa alteração oficial do currículo.'}],
        verification={'samples':samples,'verifier_type':'automated','human_pedagogical_review':False,
                      'binding_scope':'source-level; documentary gates and successor remain unverified'},
        source_reconciliation=reports,
        guarded_receipt_producer=copy.deepcopy(guarded_fingerprint),
        reviewed_delta_provenance=copy.deepcopy(provenance))
    return metadata


def prepare_reviewed_payload(root, *, created_at):
    """Authenticate exact reviewed artifacts and prepare writer inputs only."""
    root=Path(root).resolve(strict=True)
    if _code_hashes(_MODULE_ROOT)!=_LOADED_CODE_HASHES:
        raise ValueError('reviewed producer code changed')
    manifest_bytes=(root/BASE_PATH).read_bytes(); draft_bytes=(root/DRAFT_PATH).read_bytes()
    if _sha(manifest_bytes)!=BASE_SHA or _sha(draft_bytes)!=DRAFT_SHA:raise ValueError('reviewed metadata inputs changed')
    manifest=json.loads(manifest_bytes); draft=json.loads(draft_bytes)
    if (manifest.get('id')!=BASE or draft.get('source_id')!=SOURCE or draft.get('base_publication')!=BASE
        or draft.get('base_manifest_sha256')!=BASE_SHA or draft.get('source_delta_sha256')!=DELTA_SHA
        or draft.get('source_pdf_sha256')!=PDF_SHA):raise ValueError('reviewed draft identity mismatch')
    scoped=prepare_reviewed_to(root)
    schema=root/manifest['schema_path']
    if not schema.is_file() or _sha(schema.read_bytes())!=manifest['schema_sha256']:
        raise ValueError('base schema changed')
    guarded_fingerprint=guarded_producer_fingerprint(schema)
    provenance={'method':'reviewed-to-ei-source-delta/1','base_manifest_sha256':BASE_SHA,
                'source_delta_sha256':DELTA_SHA,'sample_drafts_sha256':DRAFT_SHA,
                'source_pdf_sha256':PDF_SHA,'relation_method':'exact-base-relations',
                'producer_code_sha256':copy.deepcopy(_LOADED_CODE_HASHES),
                'scope':'automated source-level preparation; no whole-source or national acceptance'}
    metadata=build_metadata(manifest,scoped,draft['samples'],base_sha=BASE_SHA,base_path=BASE_PATH,
        target_source=SOURCE,created_at=created_at,guarded_fingerprint=guarded_fingerprint,provenance=provenance)
    if (_code_hashes(_MODULE_ROOT)!=_LOADED_CODE_HASHES or _sha((root/BASE_PATH).read_bytes())!=BASE_SHA
            or _sha((root/DRAFT_PATH).read_bytes())!=DRAFT_SHA):
        raise ValueError('reviewed producer or metadata inputs changed during preparation')
    plan=plan_receipt_resources(metadata,scoped['items'],scoped['relations'])
    if plan['relation_count']!=len(scoped['relations']):
        raise ValueError('writer would drop an affected relation')
    return {'metadata':metadata,'items':scoped['items'],'relations':scoped['relations'],
            'plan':plan,'preservation':scoped['preservation']}


def write_reviewed_payload(claim, payload):
    """Write an already prepared payload only through an admitted claim.

    This function does not authenticate or acquire the claim's lease; the
    executor and ReceiptClaim remain responsible for admission and retention.
    The writer rejects changed metadata, collections or plan before committing.
    """
    if _code_hashes(_MODULE_ROOT)!=_LOADED_CODE_HASHES:
        raise ValueError('reviewed producer code changed before writing')
    if (not isinstance(payload,dict) or payload.get('plan')!=claim.plan
        or payload.get('metadata',{}).get('reviewed_delta_provenance',{}).get('producer_code_sha256')!=_LOADED_CODE_HASHES):
        raise ValueError('claim or reviewed producer binding mismatch')
    return write_claimed_receipt(claim,payload['metadata'],payload['items'],payload['relations'])
