"""Test the read/write/close CLI using only temporary synthetic gates."""
import contextlib
import importlib.util
import io
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/ops-long-run.py"
SPEC = importlib.util.spec_from_file_location("ops_long_run", SCRIPT)
MON = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MON)
UFS = "AC AL AM AP BA CE DF ES GO MA MG MS MT PA PB PE PI PR RJ RN RO RR RS SC SE SP TO".split()


class LongRunTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        (self.root / "scripts").mkdir()
        (self.root / "scripts/ops-long-run.py").write_bytes(SCRIPT.read_bytes())
        (self.root / "var/jobs").mkdir(parents=True)
        self.save("manifest.json", {"id": "test-publication"})
        self.save("overlay.json", {"test": True})
        gate = self.gate({"CE", "SP", "PA"})
        ref = self.save("base.json", gate)
        for name, value in {"ROOT": self.root, "BASE_GATE": "base.json", "BASE_GATE_HASH": ref["sha256"],
                            "BASE_MANIFEST": "manifest.json"}.items():
            active = patch.object(MON, name, value)
            active.start()
            self.addCleanup(active.stop)
        self.start = datetime.now(timezone.utc)
        self.result("init", "--owner", "integrador", at=self.start)

    def save(self, name, data):
        (self.root / name).write_text(json.dumps(data))
        return MON.pin(self.root, name)

    def gate(self, ready):
        return {"profile": "progressive", "ufs_required": 27, "ufs_progressive_ready": len(ready),
                "required_scopes": 27, "progressive_ready_scopes": len(ready),
                "publication": "test-publication", "bundle_sha256": MON.pin(self.root, "manifest.json")["sha256"],
                "scope_readiness": [{"uf": uf, "stage": "EF", "component": "Arte", "progressive_ready": uf in ready} for uf in UFS],
                "coverage": [{"uf": uf, "progressive_ready": uf in ready} for uf in UFS],
                "inventory_overlay": MON.pin(self.root, "overlay.json")}

    def compose(self, directory, parent):
        (self.root / directory).mkdir()
        plan = self.save(f"{directory}/plan.json", {"base": parent})
        parent_id = MON.pinned_json(self.root, parent)["id"]
        metadata = {"plan_path": plan["path"], "plan_sha256": plan["sha256"], "base_manifest_sha256": parent["sha256"]}
        update = {"plan_sha256": plan["sha256"], "base_artifact_sha256": parent["sha256"], "base_publication": parent_id,
                  "target_source_ids": ["se-curriculo-em"], "source_metadata_target_ids": []}
        candidate = self.save(f"{directory}/snapshot.manifest.json", {"id": directory, "parent_publication": parent_id,
                                                                      "update_scope": update, "common_base_consolidation": metadata})
        hashes = {"items": "a" * 64, "relations": "b" * 64}
        receipt = self.save(f"{directory}/preservation-report.json", {
            "version": "common-base-preservation/1", "status": "composed_private", "outside_target_bytes_equal": True,
            "manifest_path": candidate["path"], "candidate_publication": directory, "candidate_manifest_sha256": candidate["sha256"],
            "outside_target_before_jsonl_sha256": hashes, "outside_target_jsonl_sha256": hashes,
            "plan_sha256": plan["sha256"], "base_manifest_sha256": parent["sha256"], "base_publication": parent_id,
        })
        return candidate, receipt

    def result(self, command, *args, at=None, code=0):
        with patch("sys.argv", ["monitor", command, "test-run", *args]), patch.object(MON, "now", return_value=at or self.start):
            output, error = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(error):
                self.assertEqual(MON.main(), code, error.getvalue())
        return json.loads(output.getvalue()) if output.getvalue() else error.getvalue()

    def test_missing_heartbeat_and_heartbeat_without_progress(self):
        later = self.start + timedelta(minutes=61)
        self.assertEqual(self.result("status", at=later, code=2)["alerts"], ["stale_heartbeat", "no_new_evidence"])
        self.assertEqual(self.result("watch", at=later, code=2)["alerts"], ["stale_heartbeat", "no_new_evidence"])
        self.result("heartbeat", "--note", "conferindo página", at=later)
        self.assertEqual(self.result("status", at=later, code=2)["alerts"], ["no_new_evidence"])
        self.save("receipt.json", {"text_sha256": "documentary pin"})
        report = self.result("checkpoint", "--note", "nova prova", "--evidence", "receipt.json", at=later)
        self.assertEqual(report["alerts"], [])
        self.assertEqual(report["gate_ready_ufs"], ["CE", "PA", "SP"])
        self.assertEqual(report["minutes_without_gate_gain"], 61)
        self.save("copy.json", {"text_sha256": "documentary pin"})
        self.assertIn("já registrada", self.result("checkpoint", "--note", "cópia", "--evidence", "copy.json", at=later, code=1))
        self.save("receipt.json", {"changed": True})
        self.assertIn("mudou", self.result("checkpoint", "--note", "reescrita", "--evidence", "receipt.json", at=later, code=1))

    def test_failed_delivery_preserves_record_and_success_is_terminal(self):
        path = self.root / "var/jobs/test-run/retention.json"
        before = path.read_bytes()
        close = ["--outcome", "delivered", "--note", "fechamento", "--evidence", "candidate.json", "--manifest", "manifest.json"]
        gate = self.gate({"CE", "SP", "PA", "RS"})
        self.save("candidate.json", gate)
        self.result("close", *close, code=1)
        gate = self.gate(MON.TARGET)
        gate["scope_readiness"][0]["component"] = "Outro"
        self.save("candidate.json", gate)
        self.assertIn("denominador", self.result("close", *close, code=1))
        gate = self.gate(MON.TARGET)
        gate["coverage"][0]["progressive_ready"] = True
        self.save("candidate.json", gate)
        self.assertIn("Cobertura", self.result("close", *close, code=1))
        gate = self.gate(MON.TARGET)
        gate["inventory_overlay"]["sha256"] = "incorrect"
        self.save("candidate.json", gate)
        self.assertIn("Overlay", self.result("close", *close, code=1))
        self.assertEqual(path.read_bytes(), before)
        original = MON.pin(self.root, "manifest.json")
        first, first_receipt = self.compose("se-em", original)
        last, receipt = self.compose("se-ef", first)
        self.save("candidate.json", self.gate(MON.TARGET))
        close += ["--preservation", receipt["path"]]
        self.assertIn("sucessor", self.result("close", *close, code=1))
        close[close.index("--manifest") + 1] = last["path"]
        gate = self.gate(MON.TARGET)
        gate.update(bundle_sha256=last["sha256"], publication="se-ef")
        self.save("candidate.json", {**gate, "inventory_overlay": None})
        self.assertIn("overlay explícito", self.result("close", *close, code=1))
        self.save("candidate.json", gate)
        parent_receipt = MON.pinned_json(self.root, first_receipt)
        self.save(first_receipt["path"], {**parent_receipt, "base_publication": "wrong-ancestor"})
        self.assertIn("Publicação-pai", self.result("close", *close, code=1))
        self.save(first_receipt["path"], {**parent_receipt, "outside_target_bytes_equal": False})
        self.assertIn("preservação", self.result("close", *close, code=1))
        self.save(first_receipt["path"], parent_receipt)
        report = self.result("close", *close)
        self.assertEqual(len(report["last_event"]["preservation_chain"]), 2)
        self.assertEqual(report["state"], "delivered")
        self.assertEqual(report["gate_ready_ufs"], ["CE", "PA", "SE", "SP"])
        self.assertEqual(self.result("status", at=self.start + timedelta(days=3))["alerts"], [])
        self.assertIn("encerrada", self.result("heartbeat", "--note", "late", code=1))
        self.result("init", "--owner", "other", code=1)


if __name__ == "__main__":
    unittest.main()
