"""Verify a reviewed typography-only sample against a pinned source and item.

A reviewed line-wrap edit is not a literal transcription. This module never
modifies a corpus; its caller must represent the sample as non-literal and
retain original evidence. The package's peer attestation supplies the lexical
judgment; the verifier cannot decide whether other hyphens are discretionary.
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from pathlib import Path

from typographic_span_proof import verify_typographic_span_package

_SHA = re.compile(r'^[a-f0-9]{64}$')
_LIMIT = 64 * 1024 * 1024


def _read(root, pin, limit=_LIMIT):
    if not isinstance(pin, dict) or set(pin) != {'path', 'sha256'}:
        raise ValueError('proof pin invalid')
    path, sha = pin['path'], pin['sha256']
    if not isinstance(path, str) or not path or Path(path).is_absolute() or not isinstance(sha, str) or not _SHA.fullmatch(sha):
        raise ValueError('proof pin invalid')
    target = (root / path).resolve()
    if not target.is_relative_to(root) or not target.is_file() or target.stat().st_size > limit:
        raise ValueError('proof path invalid')
    content = target.read_bytes()
    if hashlib.sha256(content).hexdigest() != sha:
        raise ValueError('proof checksum mismatch')
    return content


def _vector_cell(page, x, y):
    """Reconstruct one cell from PDF vector strokes, not from supplied JSON."""
    horizontal, vertical = [], []
    for drawing in page.get_drawings():
        for op in drawing['items']:
            if op[0] == 're':
                r = op[1]
                if r.height < 2.5 and r.width > 15:
                    horizontal.append(((r.y0+r.y1)/2, r.x0, r.x1))
                elif r.width < 2.5 and r.height > 15:
                    vertical.append(((r.x0+r.x1)/2, r.y0, r.y1))
            elif op[0] == 'l':
                a,b=op[1],op[2]
                if abs(a.y-b.y)<1 and abs(a.x-b.x)>15:
                    horizontal.append(((a.y+b.y)/2,min(a.x,b.x),max(a.x,b.x)))
                elif abs(a.x-b.x)<1 and abs(a.y-b.y)>15:
                    vertical.append(((a.x+b.x)/2,min(a.y,b.y),max(a.y,b.y)))
    above=[hy for hy,x0,x1 in horizontal if hy<=y and x0-1.5<=x<=x1+1.5]
    below=[hy for hy,x0,x1 in horizontal if hy>y and x0-1.5<=x<=x1+1.5]
    if not above or not below:
        return None
    top,bottom=max(above),min(below)
    xs={round(vx,1) for vx,y0,y1 in vertical if min(y1,bottom)-max(y0,top)>2}
    left=[vx for vx in xs if vx<=x];right=[vx for vx in xs if vx>x]
    return [max(left),top,min(right),bottom] if left and right else None


def make_typographic_sample_reviewer(root):
    """Create an evaluation-local verifier with cache keyed by all immutable pins."""
    root = Path(root).resolve()
    cache = {}

    def verify(item, source, sample):
        try:
            proof = sample.get('typographic_equivalence')
            if (sample.get('literal_text_in_page') is not False or not isinstance(proof, dict)
                    or proof.get('version') != 'reviewed-line-wrap-spans/1'
                    or set(proof) != {'version', 'candidate', 'review', 'sample', 'source_sidecar', 'component_census'}):
                return False
            if (item.get('source_id') != source.get('id') or sample.get('source_id') != source.get('id')
                    or sample.get('artifact_sha256') != source.get('sha256')
                    or not isinstance(item.get('text'), str)
                    or sample.get('text_sha256') != hashlib.sha256(item['text'].encode('utf8')).hexdigest()):
                return False
            source_path = source.get('local_path')
            if not isinstance(source_path, str) or not isinstance(source.get('sha256'), str):
                return False
            key = json.dumps({'proof': proof, 'pdf': {'path': source_path, 'sha256': source['sha256']}}, sort_keys=True)
            pins = {name: proof[name] for name in ('candidate', 'review', 'sample', 'source_sidecar', 'component_census')}
            pins['pdf'] = {'path': source_path, 'sha256': source['sha256']}
            # Rehash every pin for each use: a per-evaluation cache must not
            # turn changed bytes into a valid proof on later sampled items.
            blobs = {name: _read(root, pin) for name, pin in pins.items()}
            if key not in cache:
                result = verify_typographic_span_package(
                    candidate_bytes=blobs['candidate'], review_bytes=blobs['review'],
                    sample_bytes=blobs['sample'], source_sidecar_bytes=blobs['source_sidecar'],
                    pdf_bytes=blobs['pdf'], expected_hashes={name: pins[name]['sha256'] for name in ('candidate', 'review', 'sample', 'source_sidecar', 'pdf')})
                prior = json.loads(blobs['sample'])
                candidate = json.loads(blobs['candidate'])
                census = json.loads(blobs['component_census'])
                if (prior.get('kind') != 'progressive-sample-sidecar-not-publication'
                        or prior.get('source_id') != source['id']
                        or prior.get('artifact_sha256') != source['sha256']
                        or not isinstance(prior.get('publication'), str) or not prior['publication']
                        or candidate.get('base_publication') != prior['publication']
                        or not isinstance(prior.get('manifest_sha256'), str)
                        or not _SHA.fullmatch(prior['manifest_sha256'])
                        or candidate.get('base_manifest_sha256') != prior['manifest_sha256']):
                    return False
                if (not isinstance(census.get('summary'), dict)
                        or census['summary'].get('source_id') != source['id']
                        or census['summary'].get('source_sha256') != source['sha256']):
                    return False
                rows = prior.get('samples')
                if not isinstance(rows, list):
                    return False
                by_id = {}
                for row in rows:
                    if not isinstance(row, dict) or not isinstance(row.get('item_id'), str) or row['item_id'] in by_id:
                        return False
                    by_id[row['item_id']] = row
                cache[key] = ({row['item_id']: row for row in result['items']}, by_id, census)
            verified, prior_by_id, census = cache[key]
            old = prior_by_id.get(item.get('id'))
            row = verified.get(item.get('id'))
            if not old or not row or row['proposed_text_sha256'] != sample['text_sha256']:
                return False
            # A sample binds one published item, scope, source evidence and the
            # original reviewed position; no new scope or page is inferred.
            fields = ('item_id', 'source_id', 'uf', 'stage', 'component', 'code', 'page', 'artifact_sha256', 'year_stratum')
            if any(sample.get(field) != old.get(field) for field in fields):
                return False
            if (item.get('id') != sample.get('item_id') or item.get('uf') != sample.get('uf')
                    or item.get('code') != sample.get('code') or item.get('evidence') != old.get('evidence')
                    or sample.get('evidence') != old.get('evidence') or sample.get('position') != old.get('position')):
                return False
            positions = item.get('positions')
            selected = old.get('position')
            if not isinstance(positions, list) or not isinstance(selected, list) or not selected:
                return False
            if any(not isinstance(pos, dict) or pos not in positions or pos.get('stage') != sample.get('stage')
                   or (pos.get('component') or pos.get('area')) != sample.get('component') for pos in selected):
                return False
            year = sample.get('year_stratum')
            if year is not None and (type(year) is not int or not any(year in (pos.get('years') or []) for pos in selected)):
                return False
            # Recheck the actual PDF code and physical year cell; their mere
            # equality in a rehashed sidecar does not prove either is printed.
            import pymupdf
            from position_evidence import verify_vertical_year_position
            # Geometry and text are checked against the exact bytes just
            # hashed, not a second path open that could select another file.
            with pymupdf.open(stream=blobs['pdf'], filetype='pdf') as pdf:
                page = sample.get('page')
                if type(page) is not int or not 1 <= page <= len(pdf):
                    return False
                bodies = [e for e in item['evidence'] if isinstance(e, dict)
                          and e.get('source_id') == source['id'] and e.get('page') == page
                          and e.get('evidence_role') != 'code_locator' and isinstance(e.get('bbox'), list)]
                codes = [e for e in item['evidence'] if isinstance(e, dict)
                         and e.get('source_id') == source['id'] and e.get('page') == page
                         and e.get('evidence_role') == 'code_locator' and isinstance(e.get('bbox'), list)
                         and e.get('excerpt') == sample.get('code')]
                compact = lambda value: re.sub(r'\s+', '', unicodedata.normalize('NFKC', value))
                if not isinstance(sample.get('code'), str) or not sample['code'] or not any(
                        any(pymupdf.Rect(body['bbox']).contains(pymupdf.Rect(code['bbox'])) for body in bodies)
                        and compact(pdf[page-1].get_text('text', clip=pymupdf.Rect(code['bbox']))) == compact(sample['code'])
                        for code in codes):
                    return False
                if not all(verify_vertical_year_position(item, pos, source['id'], pdf) for pos in selected):
                    return False
                # Component is anchored to the actual printed divider and a
                # pinned independent page inventory, never inferred from code.
                part = f"{sample['stage']} — {sample['component']}"
                extents = census.get('part_extents', {}).get(part)
                start = census.get('organizer_start', {}).get(part)
                dividers = [d for d in census.get('dividers', [])
                            if isinstance(d, dict) and d.get('kind') == 'component' and d.get('part') == part]
                if (not isinstance(extents, list) or page not in extents or type(start) is not int
                        or start > page or len(dividers) != 1):
                    return False
                # A real code elsewhere in a wide crop is insufficient: the
                # independent census must identify exactly one physical row,
                # and the body and code locator must lie in that same row.
                rows = [row for row in census.get('organizer_rows', []) if isinstance(row, dict)
                        and row.get('page') == page and row.get('part') == part
                        and isinstance(row.get('labels'), list) and sample['code'] in row['labels']]
                if len(rows) != 1 or not isinstance(rows[0].get('band'), list) or len(rows[0]['band']) != 2:
                    return False
                low, high = rows[0]['band']
                if (type(low) not in (int, float) or type(high) not in (int, float) or low >= high
                        or not any(abs(body['bbox'][1] - low) <= 0.5 and abs(body['bbox'][3] - high) <= 0.5
                                   and any(low - 0.5 <= code['bbox'][1] < code['bbox'][3] <= high + 0.5
                                           and pymupdf.Rect(body['bbox']).contains(pymupdf.Rect(code['bbox'])) for code in codes)
                                   for body in bodies)):
                    return False
                # The census and its pin can both be altered. Rebuild the
                # containing cell independently from the PDF's vector rules;
                # an expanded crop or a code from a neighboring row fails.
                if not any(
                        (cell := _vector_cell(pdf[page-1], (code['bbox'][0]+code['bbox'][2])/2,
                                             (code['bbox'][1]+code['bbox'][3])/2)) is not None
                        and any(all(abs(a-b)<=0.75 for a,b in zip(cell,body['bbox']))
                                and pymupdf.Rect(body['bbox']).contains(pymupdf.Rect(code['bbox']))
                                for body in bodies)
                        for code in codes):
                    return False
                divider = dividers[0]; divider_page = divider.get('page')
                if type(divider_page) is not int or not 1 <= divider_page <= start:
                    return False
                next_dividers = [d for d in census.get('dividers', [])
                                 if isinstance(d, dict) and d.get('kind') == 'component'
                                 and type(d.get('page')) is int and d['page'] > divider_page]
                next_divider = min(next_dividers, key=lambda d: d['page']) if next_dividers else None
                if next_divider and page >= next_divider['page']:
                    return False
                fold = lambda value: ''.join(ch for ch in unicodedata.normalize('NFKD', value).casefold() if not unicodedata.combining(ch))
                for boundary in [divider] + ([next_divider] if next_divider else []):
                    title, lines, boundary_page, boundary_part = (boundary.get('title'), boundary.get('title_lines'),
                        boundary.get('page'), boundary.get('part'))
                    if (not isinstance(title, str) or not isinstance(boundary_part, str)
                            or not boundary_part.startswith(sample['stage']+' — ')
                            or not 1 <= boundary_page <= len(pdf) or not isinstance(lines, list) or not lines
                            or compact(fold(title)) != compact(fold(boundary_part.split(' — ', 1)[1]))):
                        return False
                    # Native line boxes can overlap neighboring lines (e.g.
                    # tall accents). Check each declared line in its crop.
                    if any(not isinstance(line, dict) or not isinstance(line.get('text'), str)
                           or not isinstance(line.get('bbox'), list) for line in lines):
                        return False
                    declared = ' '.join(line['text'] for line in lines)
                    if (compact(fold(declared)) != compact(fold(title)) or any(
                            compact(fold(line['text'])) not in compact(fold(pdf[boundary_page-1].get_text('text', clip=pymupdf.Rect(line['bbox']))))
                            for line in lines)):
                        return False
            return True
        except (KeyError, TypeError, ValueError, OSError, RuntimeError, json.JSONDecodeError):
            return False

    return verify
