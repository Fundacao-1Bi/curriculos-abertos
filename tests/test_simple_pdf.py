import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import pymupdf

from pipeline.simple_pdf import apply_updates, candidates, extract


TEXT = "Comparar maneiras de organizar uma coleção pela sua quantidade."
SOURCE = "pe-proposta"


class SimplePdfTest(unittest.TestCase):
    def test_only_anchored_statements_and_marked_national_fallback(self):
        reference = {"EF01MA01": TEXT}
        block = "\n".join(["Exemplo de código EF01MA01 no currículo.", "Lista de referências",
                           "(EF01MA02), (EF01MA03)", "Habilidades da BNCC", "EF01MA01"])
        self.assertEqual(list(candidates(block, "EF", reference)), [("EF01MA01", TEXT, "bncc")])
        self.assertEqual(list(candidates("(EF01MA01) Exemplo usado na explicação.", "EF", reference)), [])
        self.assertEqual(list(candidates("Habilidades da BNCC\nEF01MA01", "EI", reference)), [])

    def test_extract_pdf_suffixes_pages_and_determinism(self):
        with TemporaryDirectory() as work:
            pdf = Path(work) / "documento.pdf"
            with pymupdf.open() as doc:
                for _ in range(2):
                    page = doc.new_page()
                    page.insert_text((30, 30), "(EM13CNT101FIS01PE(a)) " + TEXT)
                doc.save(pdf)
            args = (pdf, "PE", "EM", SOURCE, "Proposta", None, {})
            patch = extract(*args)
            self.assertEqual(extract(*args), patch)
            self.assertEqual(patch["fonte"]["sha256"], hashlib.sha256(pdf.read_bytes()).hexdigest())
            self.assertEqual(len(patch["aprendizagens"]), 1)
            row = patch["aprendizagens"][0]
            self.assertEqual((row["codigo"], row["paginas_pdf"], row["texto"], row["origem_texto"]),
                             ("EM13CNT101FIS01PE(a)", [1, 2], TEXT, "curriculo"))
            with self.assertRaisesRegex(ValueError, "Nenhuma habilidade"):
                extract(pdf, "PE", "EF", SOURCE, None, None, {})

    def test_same_edition_preserves_documented_occurrences_and_other_sources(self):
        with TemporaryDirectory() as work:
            directory = Path(work)
            source = {"id": SOURCE, "sha256": "a"*64, "titulo": "Proposta", "edicao": "2018", "url_oficial": None}
            updated = {"id": "pe-ef-pdf-new", "codigo": "EF01MA01", "texto": TEXT, "fonte_id": SOURCE,
                       "origem_texto": "curriculo", "origem_codigo": "pdf", "paginas_pdf": [1, 2], "anos": None,
                       "componente": None}
            old = [{**updated, "id": f"anterior-{i}", "anos": [i], "paginas_pdf": [i]} for i in (1, 2)]
            missed = {**old[0], "id": "outra-habilidade", "codigo": "EF06MA01", "paginas_pdf": [8]}
            other = {**old[0], "id": "inequivoco", "fonte_id": "pe-outro"}
            patch = {"versao_schema": 1, "uf": "PE", "etapa": "EF", "fonte": source, "aprendizagens": [updated]}
            path = directory / "pe-ef-pe-proposta.json"
            path.write_text(json.dumps(patch))
            original = {SOURCE: source.copy()}
            self.assertEqual(apply_updates("PE", "EF", old+[other, missed], original, directory), [other, *old, missed])
            self.assertEqual(apply_updates("PE", "EM", [other], original, directory), [other])
            patch["fonte"] = {**source, "edicao": "2026", "sha256": "b"*64}
            path.write_text(json.dumps(patch))
            replacement = apply_updates("PE", "EF", [old[0], other], original, directory)[1]
            self.assertEqual(replacement["id"], old[0]["id"])
            self.assertEqual(replacement["anos"], None)
            self.assertNotEqual(replacement["fonte_id"], SOURCE)
            self.assertEqual(original[SOURCE]["edicao"], "2018")
            self.assertEqual(original[replacement["fonte_id"]]["edicao"], "2026")

    def test_uncoded_revisions_use_occurrence_ids_and_bind_evidence_to_the_edition(self):
        with TemporaryDirectory() as work:
            directory = Path(work)
            source = {"id": SOURCE, "titulo": "Proposta", "sha256": "a" * 64}
            evidence = {"source_id": SOURCE, "page": 5, "excerpt": TEXT, "locator": "coluna 1"}
            first = {"id": "por-quantidade", "codigo": None, "texto": TEXT, "origem_texto": "curriculo",
                     "tipo": "objetivo_aprendizagem", "fonte_id": SOURCE, "paginas_pdf": [5], "anos": [1],
                     "componente": "Matemática", "evidencias": [evidence]}
            second = {**first, "id": "outra-coluna", "anos": [2],
                      "evidencias": [{**evidence, "locator": "coluna 2"}]}
            corrected = {**first, "texto": TEXT + " Registrar o resultado.",
                         "evidencias": [{**evidence, "excerpt": TEXT + " Registrar o resultado."}]}
            patch = {"versao_schema": 1, "uf": "PE", "etapa": "EF", "fonte": source,
                     "aprendizagens": [corrected, second]}
            path = directory / "pe-ef-pe-proposta.json"
            path.write_text(json.dumps(patch))
            sources = {SOURCE: source}
            merged = apply_updates("PE", "EF", [first], sources, directory)
            self.assertEqual(merged, [corrected, second])
            self.assertEqual(apply_updates("PE", "EF", merged, sources, directory), merged)

            sparse = {**corrected, "paginas_pdf": [], "anos": None, "componente": None}
            del sparse["evidencias"], sparse["tipo"]
            patch["aprendizagens"] = [sparse]
            path.write_text(json.dumps(patch))
            self.assertEqual(apply_updates("PE", "EF", merged, sources, directory), merged)

            newer = {**first, "id": "nova-ocorrencia", "texto": "Comparar os diferentes arranjos.",
                     "evidencias": [{**evidence, "excerpt": "Comparar os diferentes arranjos."}]}
            patch.update(fonte={**source, "sha256": "b" * 64}, aprendizagens=[newer])
            path.write_text(json.dumps(patch))
            item, = apply_updates("PE", "EF", [first], sources, directory)
            self.assertEqual(item["id"], newer["id"])
            self.assertNotEqual(item["fonte_id"], SOURCE)
            self.assertEqual(item["evidencias"][0]["source_id"], item["fonte_id"])
            self.assertEqual(item["evidencias"][0]["excerpt"], newer["texto"])
            self.assertEqual(apply_updates("PE", "EF", [item], sources, directory), [item])
