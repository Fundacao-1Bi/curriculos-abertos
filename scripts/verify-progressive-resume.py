#!/usr/bin/env python3
"""Verify a private handoff in place without running a release check or unpacking the corpus."""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "pipeline"))
from distribution import file_hash, resolve_logical_shard_path
from progressive_inventory_overlay import apply_overlay

PIN = "docs/evidence/progressive-resume-20261108.json"


def require(value, message):
    if not value:
        raise ValueError(message)


def verify(pin):
    verified = {}

    def check(path, expected):
        absolute = (ROOT / path).resolve(strict=True)
        require(absolute.is_relative_to(ROOT) and absolute.is_file(), f"Invalid file: {path}")
        if path not in verified:
            verified[path] = file_hash(absolute)
        require(verified[path] == expected, f"SHA-256 mismatch: {path}")
        return absolute

    def read(ref):
        return json.loads(check(ref["path"], ref["sha256"]).read_bytes())

    require(pin["schema"] == "curriculos/progressive-resume/1", "Unsupported checkpoint")
    candidate = pin["candidate"]
    manifest = read(candidate)
    gate = read(pin["gate"])
    overlay = pin["overlay"]
    require(manifest["id"] == candidate["id"] == gate["publication"], "Publication mismatch")
    require(candidate["sha256"] == gate["bundle_sha256"], "Gate evaluated a different artifact")
    require(gate["profile"] == "progressive" and gate["passed"] is False and
            manifest["national_release_ready"] is False, "National or profile status changed")

    # Bind to the same ordered, current inventory as the progressive release check.
    actual_files = {str(p.relative_to(ROOT)) for p in (ROOT / "data/manifests").glob("*.json")}
    require(actual_files == set(pin["inventory_files"]), "Registered manifest files changed")
    for group in ("inventory_files", "gate_inputs", "verification_code"):
        for path, sha in pin[group].items():
            check(path, sha)
    from ingest import load_sources
    _, binding = apply_overlay(ROOT, check(overlay["path"], overlay["sha256"]),
                               overlay["sha256"], load_sources(), manifest)
    require(binding == gate["inventory_overlay"] == overlay, "Census overlay mismatch")
    needed_sources = set(binding["source_ids"]) | {"se-curriculo-em"}
    sources = {source["id"]: source for source in manifest["sources"]}
    for source_id in sorted(needed_sources):
        source = sources[source_id]
        check(source["local_path"], source["sha256"])
    check(manifest["schema_path"], manifest["schema_sha256"])
    producer = manifest["producer_fingerprint"]
    check(producer["path"], producer["sha256"])

    baseline = pin["progressive"]
    scopes = gate["scope_readiness"]
    ready = sorted(row["uf"] for row in gate["coverage"] if row["progressive_ready"])
    require(ready == baseline["ready_ufs"] and len(ready) == gate["ufs_progressive_ready"]
            and len(gate["coverage"]) == gate["ufs_required"] == baseline["required_ufs"]
            and len(scopes) == gate["required_scopes"] == baseline["required_scopes"]
            and sum(row["progressive_ready"] for row in scopes) == gate["progressive_ready_scopes"]
            == baseline["ready_scopes"], "Historical gate counts differ")
    for proof in pin["proofs"]:
        check(proof["path"], proof["sha256"])

    next_ref = {"path": candidate["path"], "sha256": candidate["sha256"]}
    shards = set()

    def check_shards(publication):
        for part in publication["parts"]:
            path = part["path"]
            resolved = resolve_logical_shard_path(ROOT / "data/bundles", path)
            require(resolved.stat().st_size == part["bytes"], f"Shard size mismatch: {path}")
            check(path, part["sha256"])
            shards.add(path)

    for step in pin["lineage_newest_first"]:
        require(step["manifest"] == next_ref, f"Broken parent edge: {next_ref['path']}")
        current = read(next_ref) if next_ref["path"] != candidate["path"] else manifest
        plan = read(step["plan"])
        receipt = read(step["preservation"])
        update = current["update_scope"]
        changed = sorted(set(update["target_source_ids"]) | set(update["source_metadata_target_ids"]))
        require(changed == step["source_ids"]
                and current["id"] == step["id"] == receipt["candidate_publication"]
                and receipt["candidate_manifest_sha256"] == next_ref["sha256"]
                and receipt["plan_sha256"] == step["plan"]["sha256"] == update["plan_sha256"]
                and receipt["base_manifest_sha256"] == plan["base"]["sha256"]
                and receipt["base_publication"] == current["parent_publication"]
                and receipt["outside_target_bytes_equal"] is True,
                f"Unbound preservation or plan: {step['id']}")
        check_shards(current)
        next_ref = plan["base"]

    historical = pin["historical_integral"]
    common = historical["base"]
    require(next_ref == {"path": common["path"], "sha256": common["sha256"]}, "Missing common ancestor")
    base = read(common)
    require(base["id"] == common["id"], "Common ancestor identity mismatch")
    check_shards(base)
    integral = read(historical["report"])
    require(integral["publication"] == base["id"] and integral["bundle_sha256"] == common["sha256"]
            and integral["as_of"] == historical["as_of"]
            and sorted(row["uf"] for row in integral["coverage"] if row["ready"]) == historical["ufs"]
            and integral["ready_scopes"] == historical["scopes"]
            and integral["ufs_required"] == historical["required_ufs"], "Integral checkpoint mismatch")
    summary = dict(publication=candidate["id"], candidate_shards=len(manifest["parts"]),
                   lineage_steps=len(pin["lineage_newest_first"]), unique_lineage_shards=len(shards),
                   verified_files=len(verified), **baseline)
    return summary, verified


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list-files", action="store_true", help="Print verified repository-relative paths")
    args = parser.parse_args()
    try:
        summary, files = verify(json.loads((ROOT / PIN).read_bytes()))
    except (OSError, KeyError, TypeError, ValueError) as error:
        print(f"Checkpoint failed: {error}", file=sys.stderr)
        return 1
    if args.list_files:
        print("\n".join(sorted(set(files) | {PIN, str(Path(__file__).resolve().relative_to(ROOT))})))
    else:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
