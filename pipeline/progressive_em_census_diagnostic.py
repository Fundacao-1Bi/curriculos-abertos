"""Narrow, non-accepting diagnostic for one pinned RS EM census anchor.

This calls the same verified-workcopy loader and anchor matcher used by the
combined /2 receipt path. Its output is an observation, never a receipt or a
delivery/readiness result.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))


def _strict_pin(path_value, sha256):
    from progressive_em_canonical import _load_pinned_json_strict
    path, value = _load_pinned_json_strict(ROOT, path_value, sha256)
    return path, value


def diagnose_one_unit(*, manifest_path, manifest_sha256, proposal_path,
                      proposal_sha256, workcopy_proof_path,
                      workcopy_proof_sha256, unit_label="Quadro 5",
                      opener=None):
    """Run the real /2 workcopy anchor method for one strictly pinned unit."""
    _, manifest = _strict_pin(manifest_path, manifest_sha256)
    _, proposal = _strict_pin(proposal_path, proposal_sha256)
    if not isinstance(manifest, dict) or not isinstance(proposal, dict):
        raise ValueError("Manifest and census proposal must be JSON objects")
    if proposal.get("source_id") != "rs-rcg-em":
        raise ValueError("Diagnostic is confined to RS EM source rs-rcg-em")
    sources = [row for row in manifest.get("sources", [])
               if isinstance(row, dict) and row.get("id") == "rs-rcg-em"]
    if len(sources) != 1:
        raise ValueError("Pinned manifest must contain exactly one RS EM source")
    source = sources[0]
    if ("EM" not in source.get("stages", [])
            or source.get("sha256") != proposal.get("source_sha256")):
        raise ValueError("Proposal source identity differs from pinned manifest")
    census = proposal.get("census")
    units = census.get("units", []) if isinstance(census, dict) else []
    matches = [unit for unit in units if isinstance(unit, dict)
               and unit.get("label") == unit_label]
    if len(matches) != 1:
        raise ValueError("Pinned proposal must contain exactly one requested census unit")
    unit = matches[0]
    if (census.get("artifact_sha256") != source.get("sha256")
            or unit.get("evidence_page") != 191
            or unit.get("page_start") != 191 or unit.get("page_end") != 195
            or not isinstance(unit.get("excerpt"), str) or not unit["excerpt"].strip()):
        raise ValueError("Pinned RS MAT unit is outside the bounded p191–195 diagnostic scope")

    from progressive_em_workcopy import load_verified_workcopy, runtime_pin
    proof_ref = {"path": workcopy_proof_path, "sha256": workcopy_proof_sha256}
    workcopy = load_verified_workcopy(
        ROOT, proof_ref, manifest_path=manifest_path,
        manifest_sha256=manifest_sha256, source=source,
        expected_owner_uid=os.getuid(), expected_runtime=runtime_pin(ROOT),
        opener=opener)
    try:
        observed = workcopy.anchor_matches(source, unit)
        unit_raw = json.dumps(unit, ensure_ascii=False, sort_keys=True,
                              separators=(",", ":")).encode("utf-8")
        return {
            "schema": "curriculos/em-census-anchor-diagnostic/1",
            "status": "observed",
            "acceptance": False,
            "receipt": False,
            "source": {"id": source["id"], "sha256": source["sha256"]},
            "manifest": {"path": manifest_path, "sha256": manifest_sha256},
            "proposal": {"path": proposal_path, "sha256": proposal_sha256},
            "workcopy_proof": proof_ref,
            "unit": {"label": unit["label"], "evidence_page": unit["evidence_page"],
                     "excerpt_sha256": hashlib.sha256(unit["excerpt"].encode("utf-8")).hexdigest(),
                     "unit_sha256": hashlib.sha256(unit_raw).hexdigest()},
            "method": "VerifiedWorkcopy.anchor_matches",
            "result": {"anchor_matches": observed},
            "runtime": runtime_pin(ROOT),
            "observed_at": datetime.now(timezone.utc).isoformat(),
            "limits": ["One census anchor only", "Does not validate census completeness or samples",
                       "Does not assert reviewer identity", "Not a canonical receipt or gate result"]
        }
    finally:
        workcopy.close()


def _write_exclusive(path_value, value):
    path = (ROOT / path_value).resolve()
    if not path.is_relative_to(ROOT) or not path_value.startswith("var/jobs/"):
        raise ValueError("Diagnostic output must be a new file under var/jobs")
    raw = (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags, 0o444)
    try:
        view = memoryview(raw)
        while view:
            count = os.write(fd, view)
            if count <= 0:
                raise OSError("short write saving diagnostic output")
            view = view[count:]
        os.fsync(fd)
    finally:
        os.close(fd)
    return hashlib.sha256(raw).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--proposal", required=True)
    parser.add_argument("--proposal-sha256", required=True)
    parser.add_argument("--source-workcopy-proof", required=True)
    parser.add_argument("--source-workcopy-proof-sha256", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    try:
        result = diagnose_one_unit(
            manifest_path=args.manifest, manifest_sha256=args.manifest_sha256,
            proposal_path=args.proposal, proposal_sha256=args.proposal_sha256,
            workcopy_proof_path=args.source_workcopy_proof,
            workcopy_proof_sha256=args.source_workcopy_proof_sha256)
        digest = _write_exclusive(args.output, result)
        print(json.dumps({"output": args.output, "sha256": digest,
                          "anchor_matches": result["result"]["anchor_matches"],
                          "acceptance": False, "receipt": False}, ensure_ascii=False))
        return 0
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
