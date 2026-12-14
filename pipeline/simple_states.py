"""Convert the small state catalogues into publication 1.1 records."""
from __future__ import annotations

import hashlib
import json
import re
from functools import lru_cache
from collections import defaultdict
from pathlib import Path

if __package__:
    from .documentary_roles import LEARNING_KINDS
    from .simple_bncc import normalize_text
    from .simple_ei_evidence import EIEvidence
else:
    from documentary_roles import LEARNING_KINDS
    from simple_bncc import normalize_text
    from simple_ei_evidence import EIEvidence

UFS = "AC AL AM AP BA CE DF ES GO MA MG MS MT PA PB PE PI PR RJ RN RO RR RS SC SE SP TO".split()
REVISION = "catalogo-estadual-v1"
PROJECT_URL = "https://github.com/Fundacao-1Bi/curriculos-abertos"
# Index of the sibling collection: fontes/al/README.md, link to the approval act.
AL_REFERENCE = "https://diario.imprensaoficial.al.gov.br/apinova/api/editions/viewPdf/51513"
AL_COMPUTING_HASH = "311f02f24a9ddab150378c745378f9e757053cf81c301c47a19a3dfeeb8c494d"


def _required_text(value, field):
    if not isinstance(value, str) or not value.strip() or "\x00" in value:
        raise ValueError(f"{field}: texto obrigatório inválido")
    return value


def _unique_fields(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            raise ValueError(f"Campo JSON repetido: {key!r}")
        data[key] = value
    return data


def _read(path):
    raw = path.read_bytes()
    try:
        return json.loads(raw, object_pairs_hook=_unique_fields), hashlib.sha256(raw).hexdigest()
    except ValueError as error:
        raise ValueError(f"{path.name}: {error}") from error


def _row_sha256(row):
    canonical = json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


_LETTERS = "A-Za-zÀ-ÖØ-öø-ÿ"
_LINE_BREAK = re.compile(rf"([{_LETTERS}]+)- ([{_LETTERS}]+)")


def _line_break_revision(item_id, row, change):
    """Undo end-of-line hyphenation only where the literal PDF fragment shows the break."""
    if set(change) - {"sha256_antes", "texto", "tipo_revisao"}:
        raise ValueError(f"{item_id}: revisão de quebra de linha aceita apenas o texto")
    raw = "\n".join(entry.get("raw_text") or "" for entry in row.get("evidencias") or [])
    if row["origem_texto"] != "curriculo" or not row["paginas_pdf"] or not raw.strip():
        raise ValueError(f"{item_id}: quebra de linha exige texto do currículo com trecho bruto do PDF")
    old, pattern, cursor = row["texto"], [], 0
    matches = list(_LINE_BREAK.finditer(old))
    for match in matches:
        before, after = match.groups()
        if not re.search(rf"(?<![{_LETTERS}]){re.escape(before)}-[ \t]*\n\s*{re.escape(after)}(?![{_LETTERS}])", raw):
            raise ValueError(f"{item_id}: {match.group(0)!r} não corresponde a uma quebra de linha no PDF")
        pattern += [re.escape(old[cursor:match.start()]), re.escape(before), "-?", re.escape(after)]
        cursor = match.end()
    pattern.append(re.escape(old[cursor:]))
    if not matches or change["texto"] == old or not re.fullmatch("".join(pattern), change["texto"]):
        raise ValueError(f"{item_id}: o texto revisado só pode desfazer hifenizações de fim de linha")
    return {**row, "texto": change["texto"]}


def _apply_text_revisions(filename, rows, catalog, revisions):
    changes = revisions["particoes"].pop(filename, {})
    if not changes:
        return rows
    revised = {}
    rows_by_id = {row["id"]: row for row in rows}
    existing_locations = {(row["fonte_id"], row["codigo"], page)
                          for row in rows for page in (row["paginas_pdf"] or [])}
    for item_id, change in changes.items():
        row = rows_by_id.get(item_id)
        if row is None or _row_sha256(row) != change["sha256_antes"]:
            raise ValueError(f"{item_id}: registro diverge da entrada da revisão de texto")
        source_id = row["fonte_id"]
        source = catalog.get(source_id)
        if not source or source["sha256"] != revisions["fontes"].get(source_id):
            raise ValueError(f"{item_id}: fonte diverge da revisão de texto")
        if change.get("tipo_revisao") == "quebra_de_linha":
            revised[item_id] = [_line_break_revision(item_id, row, change)]
            continue
        if "tipo_revisao" in change:
            raise ValueError(f"{item_id}: tipo de revisão de texto não reconhecido")
        if row["origem_texto"] not in ("curriculo", None) or not row["paginas_pdf"] or "evidencias" in row:
            raise ValueError(f"{item_id}: revisão exige texto do currículo vinculado à página física")
        corrected = {**row, "texto": change["texto"], "origem_texto": "curriculo"}
        if "classificacao" in change:
            classification = change["classificacao"]
            if (row.get("tipo", "habilidade") != "habilidade"
                    or classification["tipo"] != "desdobramento"
                    or not set(row["paginas_pdf"]).issubset(classification["paginas_pdf"])
                    or any(proof.get("artifact_sha256") != source["sha256"]
                           for proof in classification["evidencias"])):
                raise ValueError(f"{item_id}: classificação documental inconsistente")
            corrected.update(tipo="desdobramento", posicoes=classification["posicoes"],
                             paginas_pdf=classification["paginas_pdf"],
                             evidencias=classification["evidencias"],
                             source_context=classification["source_context"],
                             origem_codigo="documentary_reference")
        additions = []
        for record in change.get("novas", []):
            if len(row["paginas_pdf"]) != 1:
                raise ValueError(f"{record['id']}: revisão exige uma página física para a nova ocorrência")
            code = record["codigo"]
            locations = {(source_id, code, page) for page in row["paginas_pdf"]}
            if existing_locations.intersection(locations):
                raise ValueError(f"{record['id']}: código já catalogado na página da revisão")
            existing_locations.update(locations)
            additions.append({**record, "origem_texto": "curriculo", "origem_codigo": "pdf",
                              "fonte_id": source_id, "paginas_pdf": row["paginas_pdf"]})
        revised[item_id] = [corrected, *additions]
    return [record for row in rows for record in revised.get(row["id"], [row])]


def _apply_df_associations(filename, rows, catalog, associations):
    changes = associations["particoes"].pop(filename, {})
    if not changes:
        return rows
    amended = []
    for row in rows:
        item_id = row["id"]
        change = changes.pop(item_id, None)
        if change is None:
            amended.append(row)
            continue
        source_id = row["fonte_id"]
        source = catalog.get(source_id)
        if not source or source["sha256"] != associations["fontes"].get(source_id):
            raise ValueError(f"{item_id}: fonte diverge da associação à BNCC")
        if not row["paginas_pdf"]:
            raise ValueError(f"{item_id}: associação à BNCC exige página física")
        association = change["associacao_bncc"]
        digest = _row_sha256(row)
        if digest == change["sha256_depois"] and row.get("associacao_bncc") == association:
            amended.append(row)
            continue
        if digest != change["sha256_antes"] or "associacao_bncc" in row:
            raise ValueError(f"{item_id}: registro diverge da entrada da associação à BNCC")
        code = association["codigo"]
        if association["criterio"] == "equivalencia":
            code += "DF"
        elif association["criterio"] != "texto_exato":
            raise ValueError(f"{item_id}: critério de associação desconhecido")
        if row["codigo"] is None:
            if row.get("official_code_present_in_source") is True:
                raise ValueError(f"{item_id}: código impresso ainda não identificado")
            result = {**row, "codigo": code, "origem_codigo": "inferred",
                      "official_code_present_in_source": False, "associacao_bncc": association}
        else:
            aliases = list(dict.fromkeys([*row.get("code_aliases", []), code]))
            result = {**row, "code_aliases": aliases, "associacao_bncc": association}
        if _row_sha256(result) != change["sha256_depois"]:
            raise ValueError(f"{item_id}: resultado diverge da associação à BNCC")
        amended.append(result)
    if changes:
        raise ValueError(f"{filename}: registros ausentes na associação à BNCC: {', '.join(changes)}")
    return amended


def _load_sources(directory, catalog):
    data, _ = _read(directory / "fontes.json")
    if not isinstance(data, list):
        raise ValueError(f"Lista de fontes inválida em {directory}")
    ids = set()
    for source in data:
        source_id = _required_text(source["id"], "fonte.id")
        _required_text(source["titulo"], f"{source_id}.titulo")
        if not re.fullmatch(r"[0-9a-f]{64}", source["sha256"]):
            raise ValueError(f"SHA-256 inválido em {source_id}")
        if source_id in ids:
            raise ValueError(f"Fonte duplicada: {source_id}")
        ids.add(source_id)
        if source_id in catalog and catalog[source_id]["sha256"] != source["sha256"]:
            raise ValueError(f"Edições incompatíveis da fonte {source_id}")
        entry = catalog.setdefault(source_id, source)
        if not entry.get("emissor") and source.get("emissor"):
            entry["emissor"] = source["emissor"]


def _source(entry, uf, technical=False):
    source_url = entry.get("url_oficial")
    reference = source_url or entry.get("url_referencia")
    if entry["id"] == "al-recal-computacao" and entry["sha256"] == AL_COMPUTING_HASH:
        reference = reference or AL_REFERENCE
    # official_url is mandatory in schema 1.1. Distinguish the catalogue's
    # repository from an official PDF when the input gives no document URL.
    source = {
        "id": entry["id"], "uf": uf, "title": entry["titulo"], "edition": entry.get("edicao"),
        "issuer": entry.get("emissor") or ("Currículos Abertos" if technical else "Emissor não informado no catálogo"),
        "official_url": reference or PROJECT_URL, "artifact_url": source_url,
        "sha256": entry["sha256"], "stages": [], "components": [], "normative_parts": [],
        "document_type": "catalogo_de_extracao" if technical else "documento_curricular",
        "status": "extracted_pending_reconciliation",
        "redistribution": "Consultar as condições da fonte original para reutilização das redações.",
    }
    if technical:
        source.update(input_filename=entry["arquivo"], primary_document=False,
                      error="O catálogo identifica a ocorrência. A fonte documental primária está pendente.")
    elif not source_url:
        source["error"] = ("URL do PDF pendente. A referência aponta para o ato ou catálogo de procedência."
                           if reference else "URL do documento pendente. A referência aponta para o projeto de compilação.")
    return source


def _numbers(value, field, maximum=None):
    if value is None:
        return
    if not isinstance(value, list) or any(type(n) is not int or n < 1 or (maximum and n > maximum) for n in value):
        raise ValueError(f"{field}: lista inválida")


@lru_cache(maxsize=1)
def _acre_code_origins():
    path = Path(__file__).resolve().parents[1] / "data/catalogo/ac-ef-origem-codigos.json"
    data, _ = _read(path)
    return {(item_id, digest): origin for origin in ("inferred", "pdf")
            for item_id, digest in data[origin].items()}


def _code_origin(uf, stage, row):
    if row["codigo"] is None:
        return None
    declared = row.get("origem_codigo")
    if declared:
        return declared
    if uf == "AC" and stage == "EF" and row["fonte_id"] == "ac-cru-ei-ef":
        origin = _acre_code_origins().get((row["id"], _row_sha256(row)))
        if origin:
            return origin
    return "catalogue"


def _positions(row, stage):
    if "posicoes" in row:
        positions = row["posicoes"]
        if not isinstance(positions, list) or not positions:
            raise ValueError(f"{row['id']}.posicoes: lista não vazia esperada")
        for pos in positions:
            if not isinstance(pos, dict) or pos.get("stage") != stage:
                raise ValueError(f"{row['id']}.posicoes: etapa incompatível com a partição")
            _numbers(pos.get("years"), f"{row['id']}.posicoes.years", 12)
            if pos.get("component") is not None:
                _required_text(pos["component"], f"{row['id']}.posicoes.component")
        return positions

    years, subject = row["anos"], row["componente"]
    components = subject.split(" / ") if subject else [None]
    positions = [{"stage": stage, "years": years, "component": c} for c in components]
    for position in positions:
        if row.get("faixa_etaria"):
            position["age_group"] = _required_text(row["faixa_etaria"], f"{row['id']}.faixa_etaria")
        if years:
            position["year_label"] = " / ".join(f"{year}º ano" for year in years)
    return positions


def _complete_positions(item, original, change, evidence, source_hash):
    item_id = item["id"]
    if _row_sha256(original) != change["sha256_antes"]:
        raise ValueError(f"{item_id}: registro diverge da revisão de posição")
    proofs = [evidence[key] for key in change["evidencias"]]
    if not proofs or any(
        proof["fonte_id"] != item["source_id"] or proof["sha256_fonte"] != source_hash
        for proof in proofs
    ):
        raise ValueError(f"{item_id}: fonte diverge da revisão de posição")
    if not item["paginas_pdf"]:
        raise ValueError(f"{item_id}: revisão de posição exige página física")
    if "posicoes" in change:
        reviewed_positions = _positions({**original, "posicoes": change["posicoes"]},
                                        item["positions"][0]["stage"])
        fields = ("component", "years", "age_group", "area")
        for reviewed in reviewed_positions:
            locator = reviewed.get("position_evidence", {})
            if locator.get("source_id") != item["source_id"] or type(locator.get("page")) is not int or locator["page"] < 1:
                raise ValueError(f"{item_id}: posição revisada exige cabeçalho documental")
        if original.get("posicoes") or any(
            not any(all(not previous.get(field) or previous[field] == revised.get(field)
                        for field in fields) for revised in reviewed_positions)
            for previous in item["positions"]
        ):
            raise ValueError(f"{item_id}: revisão substituiria uma posição existente")
        item["positions"] = reviewed_positions
        item["revisao_posicao"] = proofs
        return
    fields = change["campos"]
    if not fields or fields.keys() - {"component", "years", "age_group", "area"}:
        raise ValueError(f"{item_id}: campo de posição inválido")
    positions = item["positions"]
    for key, value in fields.items():
        if any(position.get(key) for position in positions):
            raise ValueError(f"{item_id}: revisão substituiria uma posição existente ({key})")
        if key == "years":
            _numbers(value, f"{item_id}.positions.years", 12)
            if not value:
                raise ValueError(f"{item_id}: anos vazios na revisão")
        else:
            _required_text(value, f"{item_id}.positions.{key}")
    components = fields.get("component", "").split(" / ")
    updated = [{**position, **fields} for position in positions]
    if "component" in fields:
        updated = [{**position, "component": component}
                   for position in updated for component in components]
    for position in updated:
        if "years" in fields and not position.get("year_label"):
            position["year_label"] = " / ".join(f"{year}º ano" for year in fields["years"])
    item["positions"] = updated
    item["revisao_posicao"] = proofs


def _evidence(row, source_id, filename, excerpt):
    pages = row["paginas_pdf"] or []
    if "evidencias" in row:
        evidence = row["evidencias"]
        if not isinstance(evidence, list) or not evidence:
            raise ValueError(f"{row['id']}.evidencias: lista não vazia esperada")
        observed_pages = set()
        for entry in evidence:
            if not isinstance(entry, dict) or entry.get("source_id") != source_id or "page" not in entry:
                raise ValueError(f"{row['id']}.evidencias: fonte ou localizador inválido")
            _required_text(entry.get("excerpt"), f"{row['id']}.evidencias.excerpt")
            page = entry["page"]
            if page is None:
                _required_text(entry.get("section"), f"{row['id']}.evidencias.section")
            elif type(page) is int and page > 0:
                observed_pages.add(page)
            else:
                raise ValueError(f"{row['id']}.evidencias: página física inválida")
        if set(pages) != observed_pages:
            raise ValueError(f"{row['id']}.evidencias: divergência com paginas_pdf")
        return evidence

    entry = {"source_id": source_id, "excerpt": excerpt}
    for key, field in (("section", "secao"), ("locator", "localizador")):
        if row.get(field) is not None:
            entry[key] = _required_text(row[field], f"{row['id']}.{field}")
    if pages:
        return [{**entry, "page": page} for page in pages]
    entry.setdefault("section", f"Catálogo {filename} · registro {row['id']}")
    return [{**entry, "page": None}]


def _convert(row, uf, stage, filename, source_id):
    item_id = _required_text(row["id"], "id")
    text = _required_text(row["texto"], f"{item_id}.texto")
    code = row["codigo"]
    if code is not None:
        _required_text(code, f"{item_id}.codigo")
    kind = row.get("tipo", "objetivo_aprendizagem" if stage == "EI" else "habilidade")
    supported = (("objetivo_aprendizagem", "direito_aprendizagem", "aprendizagem_especifica") if stage == "EI"
                 else LEARNING_KINDS | {"desdobramento"})
    if not isinstance(kind, str) or kind not in supported:
        raise ValueError(f"{item_id}: tipo de registro {stage} inválido")
    pages, years, subject = row["paginas_pdf"], row["anos"], row["componente"]
    _numbers(pages, f"{item_id}.paginas_pdf")
    _numbers(years, f"{item_id}.anos", 12)
    if pages and not row["fonte_id"]:
        raise ValueError(f"{item_id}: página associada a fonte desconhecida")
    if subject is not None:
        _required_text(subject, f"{item_id}.componente")
    positions = _positions(row, stage)
    origin = row["origem_texto"]
    if origin not in (None, "curriculo", "bncc"):
        raise ValueError(f"{item_id}: origem_texto inválida")
    code_origin = _code_origin(uf, stage, row)
    notes = []
    association = row.get("associacao_bncc")
    if association:
        national_code = association["codigo"]
        if association["criterio"] == "texto_exato":
            notes.append(f"O catálogo associou a habilidade {national_code} da BNCC por coincidência de redação.")
        elif association["criterio"] == "equivalencia":
            notes.append(f"O catálogo atribuiu {national_code}DF por equivalência editorial com {national_code} da BNCC. "
                         f"{association['justificativa']}")
    elif code_origin == "inferred":
        notes.append("O catálogo atribui o código BNCC por correspondência com o registro estadual.")
    elif code_origin == "collective_adoption":
        notes.append("O currículo declara a adoção do conjunto de habilidades da BNCC do componente. "
                     "O código identifica uma habilidade desse conjunto.")
    elif code_origin == "documentary_reference":
        notes.append("O código consta na coluna de referências do objetivo estadual.")
    if origin == "bncc":
        notes.append("O enunciado vem do vocabulário nacional da BNCC.")
    elif origin is None:
        notes.append("A origem da redação permanece indeterminada no catálogo.")
    if not row["fonte_id"]:
        notes.append("O documento estadual desta ocorrência ainda precisa ser identificado.")
    elif not pages:
        notes.append("A página física desta ocorrência ainda precisa ser identificada.")
    # The state page can show adoption of a code without reproducing the national wording.
    excerpt = text
    if origin != "curriculo" and row["fonte_id"]:
        excerpt = f"Registro {item_id}" + (f" · {code}" if code else "")
    evidence = _evidence(row, source_id, filename, excerpt)
    parent_id = None
    if kind == "aprendizagem_especifica" and stage == "EI":
        parent_id = _required_text(row.get("source_context", {}).get("objetivo_associado_id"),
                                   f"{item_id}.source_context.objetivo_associado_id")
    result = {key: value for key, value in row.items() if key not in {"id", "codigo", "texto"}}
    result.update(id=item_id, code=code, text=text, normalized_text=normalize_text(text),
                  source_id=source_id, curriculum_id=source_id, uf=uf,
                  kind=kind,
                  editorial_note=" ".join(notes) or None, parent_id=parent_id, evidence=evidence, positions=positions,
                  extraction_revision=REVISION, extraction_status="pending_documentary_review",
                  code_origin=code_origin)
    return result


def load_states(input_dir: Path, infantil_dir: Path | None = None, updates_dir: Path | None = None,
                *, associations_path: Path | None = None, positions_path: Path | None = None
                ) -> tuple[list[dict], list[dict], list[dict]]:
    """Load catalogue partitions, PDF and text revisions, and optional DF associations."""
    catalog = {}
    _load_sources(input_dir, catalog)
    if infantil_dir is not None:
        _load_sources(infantil_dir, catalog)
    revisions_path = input_dir / "revisoes-texto.json"
    revisions = {"particoes": {}}
    if revisions_path.exists():
        revisions, _ = _read(revisions_path)
        if revisions.get("versao_schema") != 1:
            raise ValueError(f"{revisions_path.name}: versão não reconhecida")
    associations = {"particoes": {}}
    if associations_path is not None:
        associations, _ = _read(associations_path)
        if associations.get("versao_schema") != 1:
            raise ValueError(f"{associations_path.name}: versão não reconhecida")
    position_reviews = {"particoes": {}, "evidencias": {}}
    if positions_path is not None:
        position_reviews, _ = _read(positions_path)
        if position_reviews.get("versao_schema") != 1:
            raise ValueError(f"{positions_path.name}: versão não reconhecida")
    ei_evidence = None
    if infantil_dir is not None:
        evidence_path = infantil_dir / "evidencias-historicas.json"
        if evidence_path.is_file():
            ei_evidence = EIEvidence(evidence_path)
    sources, items, coverage, ids = {}, [], [], set()
    by_source = defaultdict(lambda: defaultdict(set))
    for uf in UFS:
        for stage in ("EF", "EM", "EI"):
            directory = infantil_dir if stage == "EI" else input_dir
            filename = f"bnccs-{uf.lower()}-{stage.lower()}.json"
            path = directory / filename if directory is not None else None
            rows, digest = [], None
            if path is not None and path.exists():
                partition, digest = _read(path)
                if (partition["versao_schema"], partition["uf"], partition["etapa"]) != (1, uf, stage):
                    raise ValueError(f"Identidade da partição incompatível em {filename}")
                rows = partition["aprendizagens"]
                if not isinstance(rows, list):
                    raise ValueError(f"Lista de aprendizagens inválida em {filename}")
            elif stage != "EI":
                raise ValueError(f"Partição obrigatória ausente: {filename}")
            if updates_dir is not None:
                if __package__:
                    from .simple_pdf import apply_updates
                else:
                    from simple_pdf import apply_updates
                rows = apply_updates(uf, stage, rows, catalog, updates_dir)
            position_changes = position_reviews["particoes"].pop(filename, {})
            originals = {row["id"]: row for row in rows if row["id"] in position_changes}
            if stage != "EI":
                rows = _apply_text_revisions(filename, rows, catalog, revisions)
            if uf == "DF":
                rows = _apply_df_associations(filename, rows, catalog, associations)
            if not rows:
                if position_changes:
                    raise ValueError(f"{filename}: revisão de posição em partição vazia")
                if stage == "EI":
                    continue
                raise ValueError(f"Partição obrigatória vazia: {filename}")
            source_ids = set()
            missing_source = missing_page = missing_year = missing_component = 0
            for row in rows:
                primary = row["fonte_id"]
                source_id = primary if primary is not None else f"catalogo-{uf.lower()}-{stage.lower()}"
                if source_id not in sources:
                    if primary is None:
                        if source_id in catalog or digest is None:
                            raise ValueError(f"Origem técnica ambígua em {filename}: {source_id}")
                        entry = {"id": source_id, "titulo": f"Catálogo de aprendizagens de {uf} ({stage})",
                                 "sha256": digest, "arquivo": filename}
                    else:
                        if primary not in catalog:
                            raise ValueError(f"Fonte desconhecida em {filename}: {primary}")
                        entry = catalog[primary]
                    sources[source_id] = _source(entry, uf, technical=primary is None)
                if sources[source_id]["uf"] != uf:
                    raise ValueError(f"Fonte {source_id} referenciada por mais de uma UF")
                item = _convert(row, uf, stage, filename, source_id)
                if change := position_changes.pop(item["id"], None):
                    _complete_positions(item, originals.get(item["id"], row), change,
                                        position_reviews["evidencias"], sources[source_id]["sha256"])
                if stage == "EI" and ei_evidence is not None:
                    ei_evidence.apply(item, sources[source_id]["sha256"])
                if item["id"] in ids:
                    raise ValueError(f"ID de aprendizagem duplicado: {item['id']}")
                ids.add(item["id"])
                items.append(item)
                source_ids.add(source_id)
                components = by_source[source_id][stage]
                components.update(p["component"] for p in item["positions"] if p["component"])
                missing_source += not primary
                missing_page += not row["paginas_pdf"]
                missing_year += not any(p.get("years") for p in item["positions"])
                missing_component += not any(p.get("component") for p in item["positions"])
            if position_changes:
                raise ValueError(f"{filename}: registros ausentes na revisão de posição")
            coverage.append({"uf": uf, "stage": stage, "component": None, "item_count": len(rows),
                             "source_ids": sorted(source_ids), "items_without_primary_source": missing_source,
                             "items_without_pdf_page": missing_page, "items_without_year": missing_year,
                             "items_without_component": missing_component,
                             "technical_verification": "processed", "ready": False, "reconciled": False,
                             "pending": ["Cobertura integral dos documentos e componentes ainda não aferida."]})
    if revisions["particoes"]:
        raise ValueError(f"Partições sem aplicação na revisão de texto: {', '.join(revisions['particoes'])}")
    if associations["particoes"]:
        raise ValueError(f"Partições sem aplicação na associação à BNCC: {', '.join(associations['particoes'])}")
    if position_reviews["particoes"]:
        raise ValueError("Partições sem aplicação na revisão de posição")
    if ei_evidence is not None:
        ei_evidence.assert_complete()
    by_id = {item["id"]: item for item in items}
    for item in items:
        if item["parent_id"] is not None:
            parent = by_id.get(item["parent_id"])
            if (not parent or parent["kind"] != "objetivo_aprendizagem"
                    or parent["source_id"] != item["source_id"] or parent["positions"][0]["stage"] != "EI"):
                raise ValueError(f"{item['id']}: objetivo de aprendizagem de origem incompatível")
    for source in sources.values():
        stages = by_source[source["id"]]
        source["stages"] = sorted(stages)
        source["components"] = sorted(set().union(*stages.values()))
    return sorted(sources.values(), key=lambda s: s["id"]), items, coverage
