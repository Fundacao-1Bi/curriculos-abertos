#!/usr/bin/env python3
"""Plan, but do not publish, source samples after a reviewed text-only delta."""
import hashlib,json,pathlib
P=pathlib.Path(__file__).resolve().parent
paths={'census':P/'census-proposal-v2.json','delta':P/'soft-hyphen-delta-candidate.json','review':P/'independent-review-binding.json'}
pins={'census':'20e711484d945259d50e99ebad60b8564b4550d2da2da92675ac283be2407aa4','delta':'0b29314bc05a837820c283aff34bd69aa8a8f4e38c8ab875a9c522a9a5a5d732','review':'76d7a2c6cda72c7c39ece7d819194764b2e6df8fdd4172f5a741129ff3c2970d'}
for k,p in paths.items():
 if hashlib.sha256(p.read_bytes()).hexdigest()!=pins[k]:raise ValueError('input pin mismatch '+k)
census,delta,review=[json.loads(paths[k].read_bytes()) for k in ('census','delta','review')]
if not review['passed'] or review['candidate_sha256']!=pins['delta'] or review['source_sha256']!=census['source_pdf_sha256']:raise ValueError('independent review mismatch')
byid={e['item_id']:e for e in delta['entries']}; samples=[]
for s in census['samples']:
 change=byid.get(s['item_id']); old=s['text_sha256']
 if change and (change['before_sha256']!=old or change['code']!=s['code'] or change['positions']!=s['positions'] or change['literal_evidence']!=s['evidence']):raise ValueError('sample delta binding mismatch')
 samples.append({'item_id':s['item_id'],'code':s['code'],'stage':s['stage'],'component':s['component'],'age_label':s['age_label'],'page':s['page'],'artifact_sha256':s['artifact_sha256'],'previous_text_sha256':old,'expected_text_sha256':change['proposed_sha256'] if change else old,'text_changes':bool(change),'changed_boundaries':len(change['boundaries']) if change else 0,'positions':s['positions'],'source_literal_evidence':s['evidence'],'binding_status':'pending_corrected_candidate_and_typographic_equivalence' if change else 'unchanged_text_still_requires_current_candidate_binding'})
if len(samples)!=15 or len({(x['component'],x['age_label']) for x in samples})!=15:raise ValueError('stratification missing')
print(json.dumps({'source_id':'to-dct-ei','base_publication':census['publication'],'base_manifest_sha256':census['manifest_sha256'],'source_pdf_sha256':census['source_pdf_sha256'],'inputs':pins,'samples_count':len(samples),'changed_sample_count':sum(x['text_changes'] for x in samples),'samples':samples,'status':'plan_only_not_publication_samples','limitations':['Literal PDF excerpts and canonical proposed text differ at the reviewed discretionary line breaks; require supported explicit equivalence in ingestion and gate.','No sample may claim the corrected text is already bound to ECA.','Final sample preservation, candidate identity, all outside-target differences and independent validation remain necessary.']},ensure_ascii=False,indent=2))
