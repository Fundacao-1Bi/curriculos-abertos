import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from pipeline.simple_bncc import code_relations, load_bncc


class SimpleBnccTest(unittest.TestCase):
    def test_df_editorial_association_links_the_unsuffixed_national_code(self):
        code = "EF35LP15"
        national = {"code": code, "id": "nacional", "text": "Opinar sobre tema escolar.",
                    "evidence": [{"section": "Tabela nacional"}]}
        state = {"id": "estadual", "code": code, "text": "OPINAR sobre tema escolar!",
                 "positions": [{"stage": "EF"}], "evidence": [{"page": 12}],
                 "associacao_bncc": {"codigo": code, "criterio": "texto_exato"}}
        link, = code_relations([national], [state])
        self.assertEqual(link["method"], "df-matching-vocabulary-wording")

        state.update(code="LP01", code_aliases=[code + "DF"], text="Expressar opinião sobre assunto escolar.")
        state["associacao_bncc"].update(criterio="equivalencia", justificativa="Mesma ação e tema.")
        link, = code_relations([national], [state])
        self.assertEqual(link["method"], "df-editorial-equivalence")
        self.assertEqual(link["scope"], "Mesma ação e tema.")
        self.assertEqual(link["origin"], "interpretacao_editorial")
        self.assertEqual(link["members"][1]["item_id"], national["id"])
        self.assertEqual(link["pedagogical_review_status"], "not_reviewed")
        state["code_aliases"] = [code]
        with self.assertRaisesRegex(ValueError, "código atribuído diverge"):
            code_relations([national], [state])

    def test_vocabulary_keys_and_inferred_relations(self):
        with TemporaryDirectory() as tmp:
            inputs = Path(tmp)
            for stage, code in [("ef", "EF35LP15"), ("ei", "EI01EF01"), ("em", "EM13CHS101")]:
                (inputs / f"bncc-{stage}.json").write_text(json.dumps({code: "Ação e história."}))
            sources, items = load_bncc(inputs)
        self.assertEqual([s["uf"] for s in sources], ["BR"] * 3)
        self.assertEqual(items[0]["positions"][0]["component"], "Escuta, fala, pensamento e imaginação")
        target = items[1]
        self.assertEqual(target["text"], "Ação e história.")
        self.assertEqual(target["positions"][0]["years"], [3, 4, 5])
        self.assertNotIn("years", items[2]["positions"][0])
        self.assertEqual(target["evidence"][0]["section"], "bncc-ef.json#/EF35LP15")
        self.assertIsNone(target["evidence"][0]["page"])
        state = {"code": "EF35LP15", "id": "local", "evidence": [{"source_id": "ac", "page": 1, "excerpt": "Texto."}]}
        rows = [state, {**state, "id": "local2", "code_origin": "inferred"},
                {**state, "id": "local3", "code": "EF35LP15AC"}, {**state, "id": "local4", "code": None}]
        relations = code_relations(items, rows)
        self.assertEqual([r["origin"] for r in relations], ["sugestao_automatica", "interpretacao_editorial"])
        self.assertEqual([r["members"][1]["item_id"] for r in relations], [target["id"]] * 2)
        self.assertTrue(all(r["pedagogical_review_status"] == "not_reviewed" for r in relations))

    def test_collective_adoption_and_references_link_their_own_documentary_evidence(self):
        code = "EF35LP15"
        national = {"code": code, "id": "nacional", "evidence": [{"section": "Tabela nacional"}]}
        for origin, method, link_origin in [("collective_adoption", "collective-vocabulary-adoption", "regra_fonte"),
                                             ("documentary_reference", "documentary-code-reference", "declaracao_fonte")]:
            with self.subTest(origin=origin):
                state_proof = {"page": 12, "excerpt": "Referência no quadro.", "evidence_role": origin}
                item = {"id": "estadual", "code": code, "code_origin": origin,
                        "evidence": [{"page": 11, "excerpt": "Enunciado estadual."}, state_proof]}
                link, = code_relations([national], [item])
                self.assertEqual(link["origin"], link_origin)
                self.assertEqual(link["method"], method)
                self.assertEqual(link["evidence"], [state_proof, national["evidence"][0]])

                item["evidence"] = [item["evidence"][0]]
                fallback, = code_relations([national], [item])
                self.assertEqual(fallback["origin"], "interpretacao_editorial")
