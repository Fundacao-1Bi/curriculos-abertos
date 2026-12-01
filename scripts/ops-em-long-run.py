#!/usr/bin/env python3
"""Metadata-only EM activity ledger; never starts, stops or approves a job."""
import argparse
from datetime import datetime, timezone
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import re
import tempfile

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('em_entry', ROOT / 'scripts/verify-em-long-run.py')
entry = importlib.util.module_from_spec(spec)
spec.loader.exec_module(entry)


def now():
    return datetime.now(timezone.utc).isoformat()


def save(path, value):
    with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, encoding='utf-8', delete=False) as stream:
        temporary = Path(stream.name)
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
        stream.flush()
        os.fsync(stream.fileno())
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def pin(path):
    path = (ROOT / path).resolve(strict=True)
    if not path.is_relative_to(ROOT) or not path.is_file():
        raise ValueError('Evidence must be a regular workspace file')
    import hashlib
    return {'path': str(path.relative_to(ROOT)), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}



def read_ledger(path, run_id):
    if path.is_symlink() or not path.is_file():
        raise ValueError('Ledger must be a regular file')
    doc = json.loads(path.read_text())
    if doc.get('schema') != 'curriculos/em-long-run-ledger/1' or doc.get('run_id') != run_id:
        raise ValueError('Ledger identity differs from requested run')
    for key in ('started_at', 'updated_at'):
        value = datetime.fromisoformat(doc[key])
        if value.tzinfo is None or value > datetime.now(timezone.utc):
            raise ValueError('Invalid ledger timestamp')
    entry.read_pin(ROOT, doc['entry'])
    last_evidence = None
    previous = datetime.fromisoformat(doc['started_at'])
    for event in doc['events']:
        at = datetime.fromisoformat(event['at'])
        if at.tzinfo is None or at < previous or at > datetime.fromisoformat(doc['updated_at']):
            raise ValueError('Invalid event timestamp sequence')
        previous = at
        if 'evidence' in event:
            entry.read_pin(ROOT, event['evidence'])
            last_evidence = event['at']
    if doc.get('last_evidence_at') != last_evidence:
        raise ValueError('Last evidence timestamp differs from immutable events')
    return doc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['init', 'heartbeat', 'checkpoint', 'status', 'close'])
    parser.add_argument('run_id')
    parser.add_argument('--entry')
    parser.add_argument('--owner')
    parser.add_argument('--note')
    parser.add_argument('--evidence')
    parser.add_argument('--outcome', choices=['completed_batch', 'partial', 'interrupted'])
    args = parser.parse_args()
    try:
        if not re.fullmatch(r'em-[a-zA-Z0-9][a-zA-Z0-9._-]{0,90}', args.run_id):
            raise ValueError('Use a new run ID beginning with em-')
        directory = ROOT / 'var/jobs' / args.run_id
        if directory.resolve() != directory:
            raise ValueError('Symlinked job directory is forbidden')
        path = directory / 'retention.json'
        if args.command == 'init':
            if not args.entry or not args.owner or not args.owner.strip():
                raise ValueError('init requires --entry and --owner')
            ref = pin(args.entry)
            checked = entry.verify(ROOT, ROOT / ref['path'])
            directory.mkdir(mode=0o700)
            at = now()
            save(path, {'schema': 'curriculos/em-long-run-ledger/1', 'run_id': args.run_id, 'owner': args.owner,
                'purpose': 'Consolidar FGB EM nacional no corpus cumulativo privado', 'state': 'running',
                'started_at': at, 'updated_at': at, 'last_evidence_at': None, 'entry': ref, 'baseline': checked,
                'resources': {'owned': [str(directory.relative_to(ROOT))], 'heavy_resources': []},
                'budget': {'scope': 'metadata_only', 'minimum_free_gib_for_heavy_work': 20},
                'retention_decision': 'Conservar eventos e provas; registrar admissao/capacidade separadas antes de recursos pesados.',
                'events': [{'kind': 'init', 'at': at}]})
        elif args.command != 'status':
            fd = os.open(directory, os.O_RDONLY)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX)
                doc = read_ledger(path, args.run_id)
                if doc.get('schema') != 'curriculos/em-long-run-ledger/1' or doc.get('state') != 'running':
                    raise ValueError('This EM ledger is invalid or closed')
                if not args.note or not args.note.strip():
                    raise ValueError('Supply --note with result, blocker and next action')
                event = {'kind': args.command, 'at': now(), 'note': args.note}
                if args.command in ('checkpoint', 'close'):
                    if not args.evidence:
                        raise ValueError('Supply immutable --evidence')
                    ref = pin(args.evidence)
                    if ref['path'] == str(path.relative_to(ROOT)):
                        raise ValueError('The ledger is not documentary evidence')
                    previous = [e['evidence'] for e in doc['events'] if 'evidence' in e]
                    if any(e['path'] == ref['path'] or e['sha256'] == ref['sha256'] for e in previous):
                        raise ValueError('Use a new useful evidence file; heartbeat records activity only')
                    event['evidence'] = ref
                    doc['last_evidence_at'] = event['at']
                if args.command == 'close':
                    if not args.outcome:
                        raise ValueError('close requires --outcome')
                    doc['state'] = args.outcome
                doc['updated_at'] = event['at']
                doc['events'].append(event)
                save(path, doc)
            finally:
                os.close(fd)
        doc = read_ledger(path, args.run_id)
        at = datetime.now(timezone.utc)
        gap = (at - datetime.fromisoformat(doc['last_evidence_at'] or doc['started_at'])).total_seconds() / 60
        silence = (at - datetime.fromisoformat(doc['updated_at'])).total_seconds() / 60
        print(json.dumps({'run_id': args.run_id, 'state': doc['state'], 'minutes_without_evidence': round(gap, 1),
                          'minutes_without_activity': round(silence, 1), 'review_blocker_now': doc['state'] == 'running' and gap >= 60,
                          'last_event': doc['events'][-1], 'national_acceptance_granted': False}, ensure_ascii=False))
        return 0
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(json.dumps({'error': str(error)}, ensure_ascii=False))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
