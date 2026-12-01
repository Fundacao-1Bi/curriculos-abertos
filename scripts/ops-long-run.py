#!/usr/bin/env python3
"""Local ledger for the private 3 -> 4 UF milestone. Run from the project directory."""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time


ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "curriculos/long-run-ledger/1"
BASE_GATE = "var/jobs/progressive-overlay-gate-20261107-r1/progressive-gate-report.json"
BASE_GATE_HASH = "82ee680b80b89fe9335227315f5c7e13b369c16c6de05bb98cb83d9bd7698c00"
BASE_MANIFEST = "data/bundles/se-em-beta-two-scope-20261107-r1/snapshot.manifest.json"
TARGET = {"CE", "PA", "SP", "SE"}
SILENCE_MINUTES = 15
NO_EVIDENCE_MINUTES = 60


def now():
    return datetime.now(timezone.utc)


def load_json(path):
    with path.open(encoding="utf-8") as file:
        return json.load(file)


def pin(root, path):
    path = (root / path).resolve(strict=True)
    relative = path.relative_to(root)
    if not path.is_file():
        raise ValueError(f"Prova precisa ser um arquivo regular: {relative}")
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return {"path": str(relative), "sha256": digest.hexdigest(), "bytes": path.stat().st_size}


def atomic_save(path, data):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False, encoding="utf-8") as file:
        temp = Path(file.name)
        try:
            json.dump(data, file, indent=2, ensure_ascii=False)
            file.write("\n")
            file.flush()
            os.fsync(file.fileno())
        except BaseException:
            temp.unlink()
            raise
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def pinned_json(root, ref):
    data = (root / ref["path"]).read_bytes()
    if hashlib.sha256(data).hexdigest() != ref["sha256"]:
        raise ValueError(f"Arquivo mudou durante a leitura: {ref['path']}")
    return json.loads(data)


def scope_map(gate):
    if gate["profile"] != "progressive" or gate["ufs_required"] != 27:
        raise ValueError("Gate deve ser nacional e do perfil progressivo.")
    rows = gate["scope_readiness"]
    scopes = {(row["uf"], row["stage"], row["component"]): row["progressive_ready"] for row in rows}
    if (len(scopes) != len(rows) or len(rows) != gate["required_scopes"]
            or any(type(approved) is not bool for approved in scopes.values())
            or sum(scopes.values()) != gate["progressive_ready_scopes"]):
        raise ValueError("Contagem ou identidade dos recortes diverge do gate.")
    return scopes


def read_gate(root, evidence, manifest_path, baseline=None):
    gate = pinned_json(root, evidence)
    manifest = pin(root, manifest_path)
    if (manifest["sha256"] != gate["bundle_sha256"]
            or pinned_json(root, manifest)["id"] != gate["publication"]):
        raise ValueError("Manifesto diverge da publicação ou hash do gate.")
    scopes = scope_map(gate)
    if baseline is not None:
        if scopes.keys() != baseline.keys():
            raise ValueError("O denominador mudou. Reconciliar explicitamente o contrato antes de contar este gate.")
        if any(approved and not scopes[key] for key, approved in baseline.items()):
            raise ValueError("Perda de recorte aprovado no checkpoint inicial.")
    states = defaultdict(list)
    for (uf, _, _), approved in scopes.items():
        states[uf].append(approved)
    coverage = {row["uf"]: row["progressive_ready"] for row in gate["coverage"]}
    if (len(coverage) != 27 or len(gate["coverage"]) != 27 or states.keys() != coverage.keys()
            or any(type(approved) is not bool or approved != all(states[uf]) for uf, approved in coverage.items())):
        raise ValueError("Cobertura por UF diverge dos recortes.")
    ready = sorted(uf for uf, approved in coverage.items() if approved)
    if len(ready) != gate["ufs_progressive_ready"]:
        raise ValueError("Total de UFs prontas diverge da cobertura.")
    result = {"report": evidence, "publication": gate["publication"], "manifest": manifest,
              "ready_ufs": ready, "ready_scopes": sum(scopes.values()), "required_scopes": len(scopes)}
    if gate.get("inventory_overlay"):
        overlay = gate["inventory_overlay"]
        result["overlay"] = pin(root, overlay["path"])
        if result["overlay"]["sha256"] != overlay["sha256"]:
            raise ValueError("Overlay diverge do hash do gate.")
    return result


def preservation_chain(root, candidate, receipt_path, base):
    """Follow immutable plan/receipt edges back to the opening artifact."""
    current = candidate
    visited = set()
    steps = []
    while current["sha256"] != base["sha256"]:
        if current["sha256"] in visited:
            raise ValueError("Ciclo na cadeia de preservação.")
        visited.add(current["sha256"])
        sibling = Path(current["path"]).parent / "preservation-report.json"
        receipt_ref = pin(root, receipt_path if not steps else sibling)
        if receipt_ref["path"] != str(sibling):
            raise ValueError("Forneça o preservation-report.json canônico ao lado do manifesto.")
        receipt = pinned_json(root, receipt_ref)
        manifest = pinned_json(root, current)
        update = manifest["update_scope"]
        metadata = manifest["common_base_consolidation"]
        plan_ref = pin(root, metadata["plan_path"])
        plan = pinned_json(root, plan_ref)
        parent = pin(root, plan["base"]["path"])
        if (receipt["version"] != "common-base-preservation/1" or receipt["status"] != "composed_private"
                or receipt["outside_target_bytes_equal"] is not True
                or receipt["manifest_path"] != current["path"]
                or receipt["candidate_manifest_sha256"] != current["sha256"]
                or receipt["candidate_publication"] != manifest["id"]
                or len({plan_ref["sha256"], receipt["plan_sha256"], metadata["plan_sha256"], update["plan_sha256"]}) != 1
                or len({parent["sha256"], plan["base"]["sha256"], receipt["base_manifest_sha256"],
                        metadata["base_manifest_sha256"], update["base_artifact_sha256"]}) != 1):
            raise ValueError("Recibo de preservação desvinculado do candidato, plano ou manifesto-pai.")
        before = receipt["outside_target_before_jsonl_sha256"]
        if (before != receipt["outside_target_jsonl_sha256"] or set(before) != {"items", "relations"}
                or not all(re.fullmatch(r"[0-9a-f]{64}", value) for value in before.values())):
            raise ValueError("Hashes de itens e relações fora do alvo divergem.")
        parent_id = pinned_json(root, parent)["id"]
        if len({parent_id, receipt["base_publication"], manifest["parent_publication"], update["base_publication"]}) != 1:
            raise ValueError("Publicação-pai diverge entre manifesto e recibo.")
        intended = set(update["target_source_ids"]) | set(update["source_metadata_target_ids"])
        if not intended.issubset({"se-curriculo-ei-ef", "se-curriculo-em"}):
            raise ValueError("Composição da rodada alterou fonte fora de Sergipe.")
        steps.append({"candidate": current, "plan": plan_ref, "preservation": receipt_ref, "base": parent,
                      "candidate_id": manifest["id"], "base_id": parent_id})
        current = parent
    if not steps or current != base:
        raise ValueError("Entrega exige sucessor com linhagem até o manifesto inicial pinado.")
    return steps


def baseline_report(root):
    ref = pin(root, BASE_GATE)
    if ref["sha256"] != BASE_GATE_HASH:
        raise ValueError("Gate inicial diverge do checkpoint fixo de 07/11.")
    return ref


def job_dir(root, run_id):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,99}", run_id):
        raise ValueError("ID de execução inválido.")
    jobs = root / "var/jobs"
    path = jobs / run_id
    if path.resolve() != path or not jobs.is_dir():
        raise ValueError("Diretório de jobs ausente ou redirecionado.")
    return path


def start(root, path, owner):
    base = read_gate(root, baseline_report(root), BASE_MANIFEST)
    at = now().isoformat()
    record = {
        "schema": SCHEMA, "run_id": path.name, "owner": owner, "purpose": "Atingir CE+PA+SP+SE no perfil progressivo privado",
        "expected_ufs": sorted(TARGET), "started_at": at, "updated_at": at, "state": "running",
        "last_evidence_at": None, "last_gate_at": None, "last_gate_gain_at": None, "baseline": base, "current_gate": base,
        "target_sources": ["se-curriculo-ei-ef", "se-curriculo-em"],
        "monitor_code": pin(root, "scripts/ops-long-run.py"), "resources": {"owned": [str((path / "retention.json").relative_to(root))]},
        "budget": {"scope": "metadata_only", "qa_or_heavy_resources": []},
        "retention_decision": "Conservar livro de eventos e provas referenciadas, revisar ao entregar sucessor.",
        "events": [{"at": at, "kind": "init"}],
    }
    path.mkdir(mode=0o700)
    atomic_save(path / "retention.json", record)


def state(path):
    record = load_json(path / "retention.json")
    if record.get("schema") != SCHEMA or record.get("run_id") != path.name:
        raise ValueError("Diretório não corresponde a uma execução deste monitor.")
    return record


def update(root, path, args):
    # All writers lock the same directory inode, including across atomic file replacements.
    fd = os.open(path, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        doc = state(path)
        if doc["state"] != "running":
            raise ValueError("Execução já encerrada. Consulte status.")
        at = now().isoformat()
        event = {"kind": args.command, "at": at, "note": args.note}
        if args.command != "heartbeat":
            evidence = pin(root, args.evidence)
            if (root / evidence["path"]).parent == path and (root / evidence["path"]).name == "retention.json":
                raise ValueError("O próprio monitor não é evidência documental.")
            for previous in [doc["baseline"]["report"]] + [e["evidence"] for e in doc["events"] if "evidence" in e]:
                if previous["path"] == evidence["path"] and previous["sha256"] != evidence["sha256"]:
                    raise ValueError("Arquivo de evidência previamente pinado mudou. Use novo caminho por revisão.")
                if args.command == "checkpoint" and previous["sha256"] == evidence["sha256"]:
                    raise ValueError("Evidência já registrada. Use heartbeat para atividade.")
            event["evidence"] = evidence
            if args.manifest:
                baseline = baseline_report(root)
                gate = read_gate(root, evidence, args.manifest, scope_map(pinned_json(root, baseline)))
                event["gate"] = gate
                if gate["ready_scopes"] > max(
                    [doc["baseline"]["ready_scopes"]] + [e["gate"]["ready_scopes"] for e in doc["events"] if "gate" in e]
                ):
                    doc["last_gate_gain_at"] = at
                doc.update(current_gate=gate, last_gate_at=at)
            if args.command == "close":
                if args.outcome == "delivered":
                    gate = event.get("gate", {})
                    if "overlay" not in gate or not TARGET.issubset(gate["ready_ufs"]):
                        raise ValueError("Entrega requer gate com CE, PA, SP, SE, --manifest e overlay explícito.")
                    if not args.preservation:
                        raise ValueError("Entrega requer --preservation do compositor.")
                    event["preservation_chain"] = preservation_chain(root, gate["manifest"], args.preservation, doc["baseline"]["manifest"])
                event["outcome"] = args.outcome
                doc["state"] = args.outcome
            doc["last_evidence_at"] = at
        doc["events"].append(event)
        doc["updated_at"] = at
        atomic_save(path / "retention.json", doc)
    finally:
        os.close(fd)


def status(doc):
    at = now()

    def minutes(timestamp):
        return (at - datetime.fromisoformat(timestamp)).total_seconds() / 60

    silence = minutes(doc["updated_at"])
    gap = minutes(doc["last_evidence_at"] or doc["started_at"])
    alerts = []
    if doc["state"] == "running":
        if silence >= SILENCE_MINUTES:
            alerts.append("stale_heartbeat")
        if gap >= NO_EVIDENCE_MINUTES:
            alerts.append("no_new_evidence")
    latest_proof = next((event for event in reversed(doc["events"]) if "evidence" in event), None)
    return {"run_id": doc["run_id"], "state": doc["state"], "alerts": alerts, "minutes_since_activity": round(silence, 1),
            "minutes_without_new_evidence": round(gap, 1), "last_evidence_at": doc["last_evidence_at"], "last_gate_at": doc["last_gate_at"],
            "minutes_without_gate_gain": round(minutes(doc["last_gate_gain_at"] or doc["started_at"]), 1),
            "gate_ready_ufs": doc["current_gate"]["ready_ufs"], "gate_ready_scopes": doc["current_gate"]["ready_scopes"],
            "gate_required_scopes": doc["current_gate"]["required_scopes"], "goal": doc["expected_ufs"],
            "last_evidence": latest_proof["evidence"] if latest_proof else None, "last_event": doc["events"][-1]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ["init", "heartbeat", "checkpoint", "status", "watch", "close"]:
        cmd = commands.add_parser(name)
        cmd.add_argument("run_id")
        if name == "init":
            cmd.add_argument("--owner", required=True)
        if name in {"heartbeat", "checkpoint", "close"}:
            cmd.add_argument("--note", required=True, help="Resultado, próximo passo ou decisão de retenção.")
        if name in {"checkpoint", "close"}:
            cmd.add_argument("--evidence", required=True, help="Arquivo de evidência estável no workspace.")
            cmd.add_argument("--manifest", help="Para registrar o gate, use o relatório em --evidence e o manifesto avaliado aqui.")
        if name == "close":
            cmd.add_argument("--preservation", help="Preservation-report.json do manifesto sucessor, exigido em delivered.")
            cmd.add_argument("--outcome", choices=["delivered", "blocked", "interrupted"], required=True)
    args = parser.parse_args()
    try:
        for field in ("owner", "note"):
            if hasattr(args, field) and not getattr(args, field).strip():
                raise ValueError(f"--{field} precisa de conteúdo.")
        path = job_dir(ROOT, args.run_id)
        if args.command == "init":
            start(ROOT, path, args.owner)
        elif args.command not in {"status", "watch"}:
            update(ROOT, path, args)
        while True:
            report = status(state(path))
            print(json.dumps(report, ensure_ascii=False), flush=True)
            if args.command != "watch" or report["alerts"] or report["state"] != "running":
                return 2 if args.command in {"status", "watch"} and report["alerts"] else 0
            time.sleep(60)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
