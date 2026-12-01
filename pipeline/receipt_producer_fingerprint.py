"""Pin the guarded receipt producer independently of extraction-cache fingerprints."""
from __future__ import annotations

import hashlib
from pathlib import Path

ROOT=Path(__file__).resolve().parent
FILES=('receipt_producer_fingerprint.py','receipt_guarded_writer.py','receipt_claim.py','receipt_workspace.py',
       'receipt_resource_plan.py','receipt_input_snapshot.py','qa_source_receipt_worker.py','se_em_delta_receipt_producer.py',
       'qa_se_em_delta_worker.py',
       'distribution.py','validate_artifact.py')


def _digest(path):
    value=hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):
            value.update(chunk)
    return value.hexdigest()


def _code_hashes():
    return {f'pipeline/{name}':_digest(ROOT/name) for name in FILES}


# The process must not publish using a module changed after it was imported.
LOADED_CODE_HASHES=_code_hashes()


def guarded_producer_fingerprint(schema_path):
    current=_code_hashes()
    if current!=LOADED_CODE_HASHES:
        raise RuntimeError('Guarded receipt producer changed after loading')
    schema=Path(schema_path)
    files={**current,f'data/schema/{schema.name}':_digest(schema)}
    encoded='\n'.join(f'{name}:{files[name]}' for name in sorted(files)).encode()
    return {'algorithm':'sha256-of-sorted-guarded-producer-file-digests',
            'sha256':hashlib.sha256(encoded).hexdigest(),'files':files}
