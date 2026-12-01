#!/usr/bin/env python3
"""Persist the already-reviewed PB source delta, not a receipt/publication.

The fixed RAW and every array are checked again by the producer. The output
is intentionally small and is never advertised as an ECA-bound artifact.
"""
import hashlib
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / 'pipeline'))
from distribution import canonical, read_publication
from pb_biology_update import prepare_pb_biology_batch, RAW_SHA, SOURCE_ID

OUTPUT = ROOT / 'var/jobs/pb-biology-source-delta-20261105/source-delta.json'
EXPECTED_DELTA = '2ac8bc819fe90973280a89d7aed4c0e205ed105651bf831bb2501fa2bdb0e7ac'
manifest = ROOT / 'data/bundles/ca-ce95aa72db0a5084067e.manifest.json'
if hashlib.sha256(manifest.read_bytes()).hexdigest() != RAW_SHA:
    raise ValueError('Historic RAW pin mismatch')
bundle = read_publication(ROOT, manifest)
sources = [s for s in bundle['sources'] if s.get('id') == SOURCE_ID]
if len(sources) != 1:
    raise ValueError('PB source missing or duplicated')
result = prepare_pb_biology_batch(ROOT, bundle['items'], bundle['relations'],
                                  bundle['verification']['samples'], sources[0])
if (result.get('delta_sha256') != EXPECTED_DELTA or len(result.get('records', [])) != 4
        or len(result.get('sample_drafts', [])) != 9):
    raise ValueError('Reviewed in-memory delta differs from the preserved v2 proof')
encoded = canonical(result) + b'\n'
fd = os.open(OUTPUT, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, 'wb') as out:
    out.write(encoded)
    out.flush()
    os.fsync(out.fileno())
print(json.dumps({'path': str(OUTPUT.relative_to(ROOT)), 'bytes': len(encoded),
                  'sha256': hashlib.sha256(encoded).hexdigest(),
                  'delta_sha256': result['delta_sha256'], 'publication_created': False}))
