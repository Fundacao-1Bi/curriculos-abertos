import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from pipeline.simple_states import UFS, _row_sha256, load_states


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")


def partition(uf, stage, rows):
    return {"versao_schema": 1, "uf": uf, "etapa": stage, "aprendizagens": rows}


def row(uf, stage, **changes):
    return {"id": f"{uf.lower()}-{stage.lower()}-000001", "codigo": "AB.001/UF",
            "texto": "Conhecer relações entre água e alimentação.", "origem_texto": "curriculo",
            "componente": "Ciências / Geografia", "anos": [1, 3], "fonte_id": uf.lower(),
            "paginas_pdf": [3, 9], **changes}


class SimpleStatesTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.sources = [{"id": uf.lower(), "titulo": f"Currículo {uf}",
                         "url_oficial": "https://example.org/curriculo", "edicao": None,
                         "sha256": f"{index:064x}"} for index, uf in enumerate(UFS)]
        write(self.root / "fontes.json", self.sources)
        for uf in UFS:
            for stage in ("EF", "EM"):
                self.set_rows(uf, stage, [row(uf, stage)])

    def set_rows(self, uf, stage, rows):
        write(self.root / f"bnccs-{uf.lower()}-{stage.lower()}.json", partition(uf, stage, rows))

    def test_position_review_preserves_raw_record_and_requires_pinned_input(self):
        original = row("PB", "EM", componente=None, anos=None)
        self.set_rows("PB", "EM", [original])
        path = self.root / "revisoes-posicao.json"
        proof = {"fonte_id": "pb", "sha256_fonte": next(
            source["sha256"] for source in self.sources if source["id"] == "pb"
        ), "paginas_pdf": [3]}
        change = {"sha256_antes": _row_sha256(original), "evidencias": ["quadro"],
                  "campos": {"area": "Matemática e suas Tecnologias", "years": [2]}}
        reviews = {"versao_schema": 1, "evidencias": {"quadro": proof},
                   "particoes": {"bnccs-pb-em.json": {original["id"]: change}}}
        write(path, reviews)
        _, items, coverage = load_states(self.root, positions_path=path)
        changed = next(item for item in items if item["id"] == original["id"])
        scope = next(scope for scope in coverage if (scope["uf"], scope["stage"]) == ("PB", "EM"))
        self.assertIsNone(changed["anos"])
        self.assertIsNone(changed["positions"][0]["component"])
        self.assertEqual([2], changed["positions"][0]["years"])
        self.assertEqual("Matemática e suas Tecnologias", changed["positions"][0]["area"])
        self.assertEqual([proof], changed["revisao_posicao"])
        self.assertEqual(0, scope["items_without_year"])
        self.assertEqual(1, scope["items_without_component"])
        self.set_rows("PB", "EM", [dict(original, texto="Texto de outra edição.")])
        with self.assertRaisesRegex(ValueError, "registro diverge"):
            load_states(self.root, positions_path=path)

    def test_documents_a_desdobramento_without_losing_an_existing_occurrence(self):
        original = row("PB", "EM", componente=None, anos=None, paginas_pdf=[3])
        self.set_rows("PB", "EM", [original])
        source_hash = next(source["sha256"] for source in self.sources if source["id"] == "pb")
        classification = {
            "tipo": "desdobramento", "paginas_pdf": [3, 4],
            "posicoes": [{"stage": "EM", "area": "Matemática e suas Tecnologias", "component": None}],
            "source_context": {"section": "Orientações"},
            "evidencias": [{"source_id": "pb", "page": page, "excerpt": "Orientação de ensino.",
                            "artifact_sha256": source_hash} for page in (3, 4)],
        }
        write(self.root / "revisoes-texto.json", {
            "versao_schema": 1, "fontes": {"pb": source_hash}, "particoes": {
                "bnccs-pb-em.json": {original["id"]: {"sha256_antes": _row_sha256(original),
                                                    "texto": original["texto"], "classificacao": classification}}
            },
        })
        revised = next(item for item in load_states(self.root)[1] if item["id"] == original["id"])
        self.assertEqual(original["codigo"], revised["code"])
        self.assertEqual(original["texto"], revised["text"])
        self.assertEqual("desdobramento", revised["kind"])
        self.assertEqual("documentary_reference", revised["code_origin"])
        self.assertEqual([3, 4], [proof["page"] for proof in revised["evidence"]])

    def test_preserves_occurrences_metadata_and_component_filters(self):
        self.set_rows("AC", "EF", [row("AC", "EF"), row("AC", "EF", id="ac-ef-000002", anos=None,
                                                       componente=None, origem_texto="bncc", paginas_pdf=[])])
        sources, items, scopes = load_states(self.root)
        self.assertEqual((27, 55, 54), (len(sources), len(items), len(scopes)))
        source = next(s for s in sources if s["id"] == "ac")
        self.assertEqual(["EF", "EM"], source["stages"])
        self.assertEqual(["Ciências", "Geografia"], source["components"])
        first, second = items[:2]
        self.assertEqual("AB.001/UF", first["code"])
        self.assertEqual([1, 3], first["positions"][1]["years"])
        self.assertEqual("Ciências / Geografia", first["componente"])
        self.assertEqual(source["id"], first["curriculum_id"])
        self.assertEqual([3, 9], [e["page"] for e in first["evidence"]])
        self.assertEqual("Conhecer relações entre água e alimentação.", first["text"])
        self.assertEqual("conhecer relacoes entre agua e alimentacao.", first["normalized_text"])
        self.assertEqual("bncc", second["origem_texto"])
        self.assertIsNone(second["positions"][0]["years"])
        self.assertIsNone(second["positions"][0]["component"])
        self.assertIsNone(second["evidence"][0]["page"])
        self.assertNotEqual(second["text"], second["evidence"][0]["excerpt"])
        self.assertEqual(2, scopes[0]["item_count"])
        self.assertEqual(1, scopes[0]["items_without_pdf_page"])

    def test_unlocated_source_and_acre_crosswalk_are_distinguished(self):
        new_source = dict(self.sources[0], id="ac-cru-ei-ef")
        write(self.root / "fontes.json", self.sources + [new_source])
        inferred = row(
            "AC", "EF", codigo="EF01GE02", componente="Geografia", anos=[1],
            fonte_id="ac-cru-ei-ef", paginas_pdf=[869],
            texto="Identificar semelhanças e diferenças entre jogos e brincadeiras de diferentes épocas e lugares.",
        )
        printed = row(
            "AC", "EF", id="ac-ef-000185", codigo="EF35LP15", componente="Língua Portuguesa", anos=[3],
            fonte_id="ac-cru-ei-ef", paginas_pdf=[1415, 1416],
            texto=("Expressão de opinião e defesa do ponto de vista sobre tema polêmico relacionado a situações "
                   "vivenciadas na escola e/ou na comunidade, utilizando registro formal e estrutura adequada à "
                   "argumentação, considerando a situação comunicativa e o tema/assunto do texto."),
        )
        self.set_rows("AC", "EF", [
            inferred, printed,
            dict(printed, id="ac-ef-555555"),
            row("AC", "EF", id="ac-ef-pdf", codigo="EF01MA02", fonte_id="ac-cru-ei-ef", origem_codigo="pdf"),
            row("AC", "EF", id="ac-ef-inferred", codigo="EF01MA02", fonte_id="ac-cru-ei-ef", origem_codigo="inferred"),
        ])
        self.set_rows("AP", "EM", [row("AP", "EM", fonte_id=None, paginas_pdf=[])])
        sources, items, scopes = load_states(self.root)
        self.assertEqual(["inferred", "pdf", "catalogue", "pdf", "inferred"], [x["code_origin"] for x in items[:5]])
        # The same ID with a corrected page or text must be classified afresh.
        self.set_rows("AC", "EF", [dict(inferred, paginas_pdf=[7])])
        self.assertEqual("catalogue", load_states(self.root)[1][0]["code_origin"])
        orphan = next(i for i in items if i["id"] == "ap-em-000001")
        tech = next(s for s in sources if s["id"] == orphan["source_id"])
        self.assertEqual("catalogo_de_extracao", tech["document_type"])
        self.assertIsNone(orphan["fonte_id"])
        self.assertIsNone(tech["artifact_url"])
        self.assertIn(orphan["id"], orphan["evidence"][0]["section"])
        self.assertEqual(1, next(s for s in scopes if s["uf"] == "AP" and s["stage"] == "EM")["items_without_primary_source"])

    def test_ei_supplement_reuses_source_and_preserves_kind_and_age(self):
        ei = self.root / "ei"
        ei.mkdir()
        write(ei / "fontes.json", [dict(self.sources[0], emissor="Conselho de Educação")])
        entry = row("AC", "EI", codigo=None, anos=[], faixa_etaria="Bebês", tipo="direito_aprendizagem")
        write(ei / "bnccs-ac-ei.json", partition("AC", "EI", [entry]))
        sources, items, scopes = load_states(self.root, ei)
        item = next(i for i in items if i["id"] == entry["id"])
        self.assertEqual("direito_aprendizagem", item["kind"])
        self.assertIsNone(item["code"])
        self.assertEqual("Bebês", item["positions"][0]["age_group"])
        self.assertEqual(55, len(scopes))
        source = next(s for s in sources if s["id"] == "ac")
        self.assertEqual(["EF", "EI", "EM"], source["stages"])
        self.assertEqual("Conselho de Educação", source["issuer"])

    def test_applies_documentary_text_revision_with_source_and_input_checks(self):
        original = row("AC", "EF", codigo="EF01CI02", texto="Primeira habilidade. (EF01CI03) Segunda habilidade.",
                       origem_texto=None, componente="Ciências", anos=[1], paginas_pdf=[3])
        self.set_rows("AC", "EF", [original])
        path = self.root / "revisoes-texto.json"
        recovered = {"id": "ac-ef-000001-separada-1", "codigo": "EF01CI03", "texto": "Segunda habilidade.",
                     "componente": "Ciências", "anos": [1]}
        revisions = {"versao_schema": 1, "fontes": {"ac": self.sources[0]["sha256"]},
                     "particoes": {"bnccs-ac-ef.json": {original["id"]: {
                         "sha256_antes": _row_sha256(original), "texto": "Primeira habilidade.", "novas": [recovered],
                     }}}}
        write(path, revisions)

        _, items, coverage = load_states(self.root)
        first, second = items[:2]
        self.assertEqual((original["id"], original["codigo"], "Primeira habilidade."),
                         (first["id"], first["code"], first["text"]))
        self.assertEqual((recovered["id"], recovered["codigo"], "pdf"),
                         (second["id"], second["code"], second["code_origin"]))
        self.assertEqual({"source_id": "ac", "page": 3, "excerpt": recovered["texto"]}, second["evidence"][0])
        self.assertEqual(2, coverage[0]["item_count"])
        self.assertEqual(original["texto"], json.loads(
            (self.root / "bnccs-ac-ef.json").read_text())["aprendizagens"][0]["texto"])

        self.set_rows("AC", "EF", [dict(original, texto="Outro conteúdo.")])
        with self.assertRaisesRegex(ValueError, "registro diverge da entrada"):
            load_states(self.root)
        self.set_rows("AC", "EF", [original])
        revisions["fontes"]["ac"] = "f" * 64
        write(path, revisions)
        with self.assertRaisesRegex(ValueError, "fonte diverge da revisão"):
            load_states(self.root)

    def test_line_break_revision_requires_the_literal_pdf_break(self):
        evidence = [{"source_id": "ac", "page": 3, "excerpt": "Experimen- tar e valorizá- las com sim- ples gestos.",
                     "raw_text": "• Experimen-\ntar e valorizá-\nlas com sim-\nples gestos."}]
        original = row("AC", "EF", codigo=None, tipo="capacidade", paginas_pdf=[3], evidencias=evidence,
                       texto="Experimen- tar e valorizá- las com sim- ples gestos.")
        self.set_rows("AC", "EF", [original])
        path = self.root / "revisoes-texto.json"

        def revise(text, **extra):
            write(path, {"versao_schema": 1, "fontes": {"ac": self.sources[0]["sha256"]},
                         "particoes": {"bnccs-ac-ef.json": {original["id"]: {
                             "sha256_antes": _row_sha256(original), "tipo_revisao": "quebra_de_linha",
                             "texto": text, **extra}}}})

        revise("Experimentar e valorizá-las com simples gestos.")
        _, items, _ = load_states(self.root)
        self.assertEqual("Experimentar e valorizá-las com simples gestos.", items[0]["text"])
        self.assertEqual(evidence, items[0]["evidence"])

        for text in ("Experimentar e valorizá-las com simples sinais.", "Experimen- tar e valorizá-las com simples gestos.",
                     original["texto"]):
            revise(text)
            with self.assertRaisesRegex(ValueError, "só pode desfazer hifenizações"):
                load_states(self.root)
        revise("Experimentar e valorizá-las com simples gestos.", novas=[])
        with self.assertRaisesRegex(ValueError, "aceita apenas o texto"):
            load_states(self.root)

        moved = dict(evidence[0], raw_text="• Experimen- tar e valorizá-\nlas com sim-\nples gestos.")
        original = dict(original, evidencias=[moved])
        self.set_rows("AC", "EF", [original])
        revise("Experimentar e valorizá-las com simples gestos.")
        with self.assertRaisesRegex(ValueError, "não corresponde a uma quebra de linha"):
            load_states(self.root)

    def test_preserves_uncoded_local_kinds_and_multipage_evidence(self):
        positions = [{"stage": "EF", "area": "Ciências da Natureza", "component": "Ciências",
                      "years": [2], "year_label": "2º ano", "position_origin": "explicit_source_column_header"}]
        evidence = [{"source_id": "ac", "page": 3, "excerpt": "Conhecer relações entre",
                     "section": "Objetivos", "locator": "célula 1", "bbox": [1, 2, 3, 4]},
                    {"source_id": "ac", "page": 9, "excerpt": "água e alimentação.",
                     "section": "Objetivos", "locator": "continuação da célula 1"}]
        first = row("AC", "EF", codigo=None, tipo="capacidade", posicoes=positions, evidencias=evidence,
                    anos=None, componente=None)
        self.set_rows("AC", "EF", [first, row("AC", "EF", id="objetivo", tipo="objetivo_aprendizagem",
                                              codigo=None, secao="Quadro do 2º ano", localizador="célula 2")])
        self.set_rows("AC", "EM", [row("AC", "EM", codigo=None, tipo="habilidade_local_sem_codigo")])
        sources, items, scopes = load_states(self.root)
        self.assertEqual([(i["kind"], i["code"], i["code_origin"]) for i in items[:3]],
                         [("capacidade", None, None), ("objetivo_aprendizagem", None, None),
                          ("habilidade_local_sem_codigo", None, None)])
        self.assertEqual(items[0]["positions"], positions)
        self.assertEqual(items[0]["posicoes"], positions)
        self.assertEqual(items[0]["evidence"], evidence)
        self.assertEqual(items[0]["evidencias"], evidence)
        self.assertEqual(items[0]["text"], first["texto"])
        self.assertEqual(items[1]["evidence"][0]["section"], "Quadro do 2º ano")
        self.assertEqual(items[1]["evidence"][0]["locator"], "célula 2")
        self.assertEqual(scopes[0]["items_without_year"], 0)
        self.assertEqual(scopes[0]["items_without_component"], 0)
        self.assertIn("Ciências", next(s for s in sources if s["id"] == "ac")["components"])

    def test_applies_df_associations_and_accepts_the_verified_post_image(self):
        infant = self.root / "ei"
        infant.mkdir()
        source = next(entry for entry in self.sources if entry["id"] == "df")
        write(infant / "fontes.json", [source])
        before = {
            "EI": row("DF", "EI", codigo=None, faixa_etaria="Bebês"),
            "EF": row("DF", "EF", codigo=None, official_code_present_in_source=False),
            "EM": row("DF", "EM", codigo="MAT47FG"),
        }
        association = {
            "EI": {"codigo": "EI01EO01", "criterio": "texto_exato"},
            "EF": {"codigo": "EF01CI01", "criterio": "texto_exato"},
            "EM": {"codigo": "EM13MAT310", "criterio": "equivalencia", "justificativa": "Mesmo objetivo."},
        }
        after = {
            stage: dict(before[stage], codigo=association[stage]["codigo"], origem_codigo="inferred",
                        official_code_present_in_source=False, associacao_bncc=association[stage])
            for stage in ("EI", "EF")
        }
        after["EM"] = dict(before["EM"], code_aliases=["EM13MAT310DF"], associacao_bncc=association["EM"])
        overlay = {"versao_schema": 1, "fontes": {"df": source["sha256"]}, "particoes": {}}
        for stage, original in before.items():
            filename = f"bnccs-df-{stage.lower()}.json"
            write((infant if stage == "EI" else self.root) / filename, partition("DF", stage, [original]))
            overlay["particoes"][filename] = {original["id"]: {
                "sha256_antes": _row_sha256(original), "sha256_depois": _row_sha256(after[stage]),
                "associacao_bncc": association[stage],
            }}
        path = self.root / "associacoes-df.json"
        write(path, overlay)

        def load():
            return {item["positions"][0]["stage"]: item
                    for item in load_states(self.root, infant, associations_path=path)[1]
                    if item["uf"] == "DF"}

        items = load()
        self.assertEqual(["EI01EO01", "EF01CI01", "MAT47FG"], [items[s]["code"] for s in ("EI", "EF", "EM")])
        self.assertEqual(["EM13MAT310DF"], items["EM"]["code_aliases"])
        self.assertIn("equivalência editorial", items["EM"]["editorial_note"])
        self.assertEqual(before["EF"]["texto"], items["EF"]["text"])
        self.assertEqual(before["EF"]["paginas_pdf"], [entry["page"] for entry in items["EF"]["evidence"]])

        self.set_rows("DF", "EM", [after["EM"]])
        self.assertEqual(items, load())
        self.set_rows("DF", "EM", [dict(after["EM"], code_aliases=["EM13MAT999DF"])])
        with self.assertRaisesRegex(ValueError, "registro diverge da entrada da associação"):
            load()

        self.set_rows("DF", "EM", [before["EM"]])
        overlay["fontes"]["df"] = "f" * 64
        write(path, overlay)
        with self.assertRaisesRegex(ValueError, "fonte diverge da associação"):
            load()

    def test_rejects_broken_identity_reference_and_coverage(self):
        evidence = {"source_id": "ac", "page": 3, "excerpt": "Conhecer relações entre"}
        cases = [
            (row("AC", "EF", fonte_id="absent"), "Fonte desconhecida"),
            (row("AC", "EF", fonte_id=None), "fonte desconhecida"),
            (row("AC", "EF", paginas_pdf=[0]), "paginas_pdf"),
            (row("AC", "EF", texto=" "), "texto"),
            (row("AC", "EF", codigo="  "), "codigo"),
            (row("AC", "EF", tipo="secao_normativa"), "tipo"),
            (row("AC", "EF", posicoes=[]), "posicoes"),
            (row("AC", "EF", posicoes=[{"stage": "EM"}]), "etapa"),
            (row("AC", "EF", evidencias=[]), "evidencias"),
            (row("AC", "EF", evidencias=[{**evidence, "source_id": "df"}]), "fonte"),
            (row("AC", "EF", evidencias=[evidence]), "paginas_pdf"),
            (row("AC", "EF", evidencias=[{**evidence, "page": True}]), "página"),
            (row("AC", "EF", id="ac-em-000001"), "duplicado"),
        ]
        for entry, error in cases:
            with self.subTest(error=error):
                self.set_rows("AC", "EF", [entry])
                with self.assertRaisesRegex(ValueError, error):
                    load_states(self.root)
        self.set_rows("AC", "EF", [])
        with self.assertRaisesRegex(ValueError, "vazia"):
            load_states(self.root)
        (self.root / "bnccs-ac-ef.json").unlink()
        with self.assertRaisesRegex(ValueError, "ausente"):
            load_states(self.root)


if __name__ == "__main__":
    unittest.main()
