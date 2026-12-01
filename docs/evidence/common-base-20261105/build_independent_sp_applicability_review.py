"""Replay the bounded local checks and write this independent audit/final report.

Web judgments are the independent auditor's recorded observations, not inferred
by this script. This runs no extraction, database, national gate or publication.
"""
from pathlib import Path
import copy
import datetime
import hashlib
import json
import sys
import pymupdf

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'pipeline'))
import ingest
import reconciliation
import release_check

HERE = Path(__file__).resolve().parent


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def write_new(p, obj):
    with p.open('x') as f:
        json.dump(obj, f, ensure_ascii=False, sort_keys=True, indent=2)
        f.write('\n')


producer_path = HERE / 'sp-applicability-review-producer.json'
producer_sha = sha(producer_path)
assert producer_sha == '4a076c75cf7ee523328871307065a623a7b67f3e8fe5a2bd2b0541548d503eb8'
producer = json.loads(producer_path.read_bytes())
sources = {s['id']: s for s in ingest.load_sources()}
facts = []
for entry in producer['sources']:
    source = sources[entry['source_id']]
    assert entry['source_artifact_sha256'] == source['sha256']
    assert entry['source_scope_sha256'] == reconciliation.source_scope_sha256(source)
    for evidence in entry['authority_evidence']:
        path = ROOT / evidence['artifact_path']
        assert sha(path) == evidence['artifact_sha256']
        with pymupdf.open(path) as pdf:
            assert 1 <= evidence['physical_page'] <= len(pdf)
            text = pdf[evidence['physical_page'] - 1].get_text('text', sort=True)
            assert release_check._normalize_document_excerpt(evidence['excerpt']) in release_check._normalize_document_excerpt(text)
        facts.append({
            'source_id': entry['source_id'], 'artifact_path': evidence['artifact_path'],
            'artifact_sha256': evidence['artifact_sha256'], 'physical_page': evidence['physical_page'],
            'role': evidence['role'], 'literal_excerpt_verified': True,
            'source_scope_sha256': entry['source_scope_sha256'],
        })

network_paths = [HERE / 'sp-applicability-audit-network.json',
                 HERE / 'sp-applicability-audit-network-cee-system-tls.json']
network = [r for p in network_paths for r in json.loads(p.read_bytes())['checks']]
matched = {r['official_url']: r for r in network if r.get('remote_bytes_match')}
assert len(matched) == 9
actor = {
    'actor_type': 'automated', 'actor_id': 'agent:sp_applicability_audit_20261105',
    'method': 'Independent review of 15 exact PDF citations and hashes, all five source/scope bindings, current official EFAPE/CEE/DOE records and nine current remote PDF byte hashes; bounded official-source negative search; no extraction pipeline or national gate executed.',
}
audit = {
    'schema_version': 'source-applicability-independent-audit/1.0',
    'report_id': 'sp-source-applicability-independent-audit-2026-11-05',
    'as_of': '2026-11-05', 'generated_at': datetime.datetime.now(datetime.timezone.utc).isoformat(),
    'auditor': actor,
    'producer': {'path': str(producer_path.relative_to(ROOT)), 'sha256': producer_sha,
                 'actor_id': producer['review']['producer']['actor_id']},
    'verdict': 'accepted_with_limits_after_explicit_editorial_corrections',
    'blocking_findings': [],
    'required_final_report_corrections': [
        {'source_id': 'sp-curriculo-em-isbn',
         'finding': 'The phrase that updating remains in progress was not proven by the deadline alone.',
         'resolution': 'Replace it with the obligation/deadline from art71 and an explicit nonclaim about completion; retain bounded negative search.'},
        {'scope': 'all five entries',
         'finding': 'Producer-only caveat is obsolete only after this independent audit.',
         'resolution': 'Replace it with accurate statement of completed automated independent documentary review; preserve all substantive source/version/scope caveats.'},
    ],
    'citation_checks': facts,
    'remote_pdf_identity': {
        'matched_count': 9, 'checks': list(matched.values()),
        'network_attempt_records': [{'path': str(p.relative_to(ROOT)), 'sha256': sha(p)} for p in network_paths],
    },
    'primary_web_review': [
        {'url': 'https://efape.educacao.sp.gov.br/curriculopaulista/',
         'observed': 'Current official indexed page identifies EI/EF2019 and EM2020 volumes and links digital complement; direct page open timed out.',
         'support': 'Official search result independently retrieved on2026-11-05.'},
        {'url': 'https://doe.sp.gov.br/executivo/secretaria-da-educacao/resolucao-seduc-n-103-de-16-de-outubro-de-2026-20261016112412202211650',
         'observed': 'Official indexed full act arts12/15 apply matrices in2027;art16 revokes156 from start2027schoolyear;art17 immediate force does not move that express repeal date.',
         'interpretation': 'SEDUC156 applicability to declared2026scope is compatible with103 publication; no2027coverage claimed.',
         'access_limit': 'Direct open gave dynamic page shell, but exact official-domain indexed act text was independently retrieved.'},
        {'url': 'https://www.ceesp.sp.gov.br/ato-do-conselho/del-236-2025/',
         'observed': 'Official act record says partial repeal of186/2020;locally pinned236 PDF art76sole paragraph explicitly preserves curricular annex;art71 establishes update process due end2026.'},
        {'url': 'https://www.ceesp.sp.gov.br/ato-do-conselho/numero-2019-169-processo-2019-157067/',
         'observed': 'Official record identifies169/2019 adoption and2019homologation.'},
        {'url': 'https://www.ceesp.sp.gov.br/ato-do-conselho/ind-247-2025/',
         'observed': 'Official record identifies digital complement approval19/11/2025 and publication24/11/2025.'},
    ],
    'scope_judgment': {
        'sp-curriculo-eief-isbn': 'Accepted consulted official2019edition in declaredEI/EFscope; no byteidentity with CEEannex inferred.',
        'sp-curriculo-em-isbn': 'Accepted retained consulted2020EMcurricular annex; no statement that2026update is finished or unfinished.',
        'sp-educacao-digital-midiatica-2026': 'Accepted current official corrected74-page publication at approved object/content level, with explicit unproved exact-copy identity vs80-pageCEEsubmission.',
        'sp-seduc156-corpo-2026': 'Accepted only state-network schoolyear2026scope; successor103applies matrices/repeal in2027.',
        'sp-seduc156-anexos-matrizes-2026': 'Accepted only regular state-network EM2026matrices; specifictechnicalmatrices and2027remain outside.',
    },
    'limitations': [
        'This is automated documentary review, not human pedagogical review or legal advice.',
        'Official negative searches are bounded; absence of every unindexed or later normative change is not proven.',
        'CEE copy identity caveats remain material and explicit. The report recognizes official consulted publications rather than claiming hash equality with historical approved annexes.',
        'No current source extraction, source reconciliation, bundle installation, journey, national gate or deployment was executed.',
        'Python urllib initially lacked a CEE certificate issuer. All four affected CEE PDFs were independently retrieved using macOS curl with normal TLS validation and exact byte matches; no insecure option was used.',
    ],
    'gate_contract_review': {
        'script': 'pipeline/release_check.py', 'script_sha256': sha(ROOT / 'pipeline/release_check.py'),
        'function': 'applicability_evidence_issues',
        'scope': 'Source hash/scope, exact as_of date, distinct automated reviewer identities, pin of this audit, authority roles, exact pinned PDF page excerpts and official publication binding.',
    },
}
audit_path = HERE / 'sp-applicability-review-audit.json'
write_new(audit_path, audit)
audit_sha = sha(audit_path)
final = copy.deepcopy(producer)
final['report_id'] = 'sp-current-source-applicability-independently-reviewed-2026-11-05'
final['generated_at'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
final['status'] = 'independently_reviewed_with_explicit_limits'
final['scope'] = 'São Paulo: consulted official EI/EF and EM curricula and regular state-network EM matrices for school year2026, independently reviewed on2026-11-05. Source/version/scope caveats remain explicit.'
final['producer_report'] = {'path': str(producer_path.relative_to(ROOT)), 'sha256': producer_sha}
final['review'] = {
    'producer': producer['review']['producer'], 'independent_auditor': actor,
    'evidence_path': str(audit_path.relative_to(ROOT)), 'evidence_sha256': audit_sha,
}
final['non_claims'] = [s for s in final['non_claims'] if 'producer draft' not in s]
final['non_claims'].append('Completed automated independent documentary review does not itself mean APP-01, extraction, curriculum reconciliation, national release, or product acceptance has been executed or passed.')
for entry in final['sources']:
    entry['caveats'] = [s for s in entry['caveats'] if not s.startswith('Producer-only review')]
    if entry['source_id'] == 'sp-curriculo-em-isbn':
        entry['caveats'] = ['Art71 requires updating by the end of2026; this review does not assert whether that process has finished. The consulted2020annex is expressly retained by art76 and remains the publication linked by EFAPE at the date reviewed.']
    entry['caveats'].append('Automated producer and independent documentary auditor reviewed this declared source/scope on2026-11-05; no blanket legal or pedagogical validity beyond the evidence and caveats is claimed.')
    for evidence in entry['authority_evidence']:
        evidence['citation_verification'] = 'Independent auditor verified exact local PDF hash, physical page and normalized literal excerpt on2026-11-05; no extraction pipeline was run.'
final_path = HERE / 'sp-source-applicability-20261105.json'
write_new(final_path, final)
final_sha = sha(final_path)
issues = {}
for entry in final['sources']:
    source = copy.deepcopy(sources[entry['source_id']])
    source['applicability_evidence'] = {'path': str(final_path.relative_to(ROOT)), 'sha256': final_sha}
    issues[source['id']] = release_check.applicability_evidence_issues(source, '2026-11-05')
assert not any(issues.values()), issues
check_path = HERE / 'sp-applicability-contract-check-20261105.json'
write_new(check_path, {
    'source_report': {'path': str(final_path.relative_to(ROOT)), 'sha256': final_sha},
    'audit': {'path': str(audit_path.relative_to(ROOT)), 'sha256': audit_sha},
    'as_of': '2026-11-05', 'function': 'pipeline/release_check.py:applicability_evidence_issues',
    'issues_by_source': issues, 'passed': True,
    'scope': 'Five source applicability contracts only; not national gate.',
})
print(json.dumps({'audit': str(audit_path.relative_to(ROOT)), 'audit_sha256': audit_sha,
                  'final_report': str(final_path.relative_to(ROOT)), 'final_sha256': final_sha,
                  'contract_check': str(check_path.relative_to(ROOT)), 'five_source_contract_passed': True}))
