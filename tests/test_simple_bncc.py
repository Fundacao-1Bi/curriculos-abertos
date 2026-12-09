import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from pipeline.simple_bncc import code_relations, load_bncc


class SimpleBnccTest(unittest.TestCase):
    def test_catalogue_includes_pinned_documentary_evidence_and_classification(self):
        sources, items = load_bncc(Path(__file__).resolve().parents[1] / "data/catalogo/br")
        by_code = {item["code"]: item for item in items}
        self.assertEqual(5, len(sources))
        self.assertTrue(all(item["evidence"][1]["page"] > 0 for item in items))
        age = by_code["EI01EO01"]["positions"][0]
        self.assertEqual(("Bebês", 0, 18), (age["age_group"], age["age_min_months"], age["age_max_months"]))
        self.assertEqual("Ciências da Natureza", by_code["EF01CI01"]["positions"][0]["area"])
        variant = by_code["EF05CO11"]["evidence"][1]
        self.assertEqual(("EF05CO011", 36), (variant["printed_code"], variant["page"]))
        self.assertNotIn("years", by_code["EM13CHS101"]["positions"][0])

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

    def test_acre_uncoded_capacity_preserves_multiple_inferred_associations(self):
        codes = ("EF05GE03", "EF05GE04")
        nationals = [{"code": code, "id": f"br-bncc-{code}", "evidence": [{"section": code}]}
                     for code in codes]
        evidence = [{"source_id": "ac-cru-ei-ef", "page": page, "excerpt": "Capacidade estadual."}
                    for page in (12, 13)]
        correspondences = [{"codigo": code, "origem": "inferred", "pagina_bncc": 381,
                            "justificativa": f"Relação editorial com {code}."} for code in codes]
        item = {"id": "ac-ef-local", "code": None, "positions": [{"stage": "EF"}],
                "evidence": evidence, "correspondencias_bncc": correspondences}

        links = code_relations(nationals, [item])
        self.assertEqual([link["id"] for link in links], [f"bncc:ac-ef-local:{code}" for code in codes])
        self.assertEqual([link["scope"] for link in links], [c["justificativa"] for c in correspondences])
        for link, national in zip(links, nationals):
            self.assertEqual(link["method"], "crosswalk-of-state-capacity")
            self.assertEqual(link["origin"], "interpretacao_editorial")
            self.assertEqual(link["pedagogical_review_status"], "not_reviewed")
            self.assertEqual(link["publication_status"], "candidate_pending")
            self.assertEqual(link["evidence"], [*evidence, national["evidence"][0]])
        self.assertIsNone(item["code"])

        coded = {**item, "code": codes[0], "code_origin": "inferred"}
        existing = code_relations(nationals, [{**coded, "correspondencias_bncc": []}])
        self.assertEqual(code_relations(nationals, [coded]), [*existing, links[1]])

        with self.assertRaisesRegex(ValueError, "incompatível com a etapa"):
            code_relations(nationals, [{**item, "positions": [{"stage": "EM"}]}])
        with self.assertRaisesRegex(ValueError, "exige origem e justificativa"):
            missing_rationale = {**correspondences[0], "justificativa": ""}
            code_relations(nationals, [{**item, "correspondencias_bncc": [missing_rationale]}])

    def test_printed_national_variant_requires_matching_text_and_position(self):
        code, printed_code = "EF05CO11", "EF05CO011"
        vocabulary = {"source_id": "br-vocabulario-bncc-ef", "section": f"bncc-ef.json#/{code}"}
        printed = {"source_id": "br-bncc-computacao-2022", "page": 36, "printed_code": printed_code}
        position = {"stage": "EF", "component": "Computação"}
        original = "Identificar a adequação de diferentes tecnologias computacionais na resolução de problemas."
        national = {"id": f"br-bncc-{code}", "code": code, "text": original,
                    "positions": [position], "evidence": [vocabulary, printed]}
        state_proof = {"source_id": "documento-estadual", "page": 53}
        state = {"id": "local", "code": printed_code, "text": original,
                 "positions": [position], "evidence": [state_proof]}

        link, = code_relations([national], [state])
        self.assertEqual(link["id"], f"bncc:local:{code}")
        self.assertEqual(link["method"], "documented-national-printed-code")
        self.assertEqual(link["technical_validation_status"], "documented_printed_code")
        self.assertEqual(link["evidence"], [state_proof, vocabulary, printed])
        self.assertEqual(state["code"], printed_code)

        direct, = code_relations([national], [{**state, "code": code}])
        self.assertEqual(direct["method"], "exact-vocabulary-code")
        self.assertEqual(direct["evidence"], [state_proof, vocabulary])
        for incompatible in ({"text": "Texto diferente."}, {"positions": [{**position, "stage": "EM"}]},
                             {"positions": [{**position, "component": "Ciências"}]}):
            with self.subTest(incompatible=incompatible):
                self.assertEqual(code_relations([national], [{**state, **incompatible}]), [])
        self.assertEqual(code_relations([{**national, "evidence": [vocabulary, {**printed, "page": None}]}], [state]), [])
