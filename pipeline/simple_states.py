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
else:
    from documentary_roles import LEARNING_KINDS
    from simple_bncc import normalize_text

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
        catalog.setdefault(source_id, source)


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
        digest = hashlib.sha256(json.dumps(row, ensure_ascii=False, sort_keys=True,
                                          separators=(",", ":")).encode()).hexdigest()
        origin = _acre_code_origins().get((row["id"], digest))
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
    supported = ("objetivo_aprendizagem", "direito_aprendizagem") if stage == "EI" else LEARNING_KINDS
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
    if code_origin == "inferred":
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
    result = {key: value for key, value in row.items() if key not in {"id", "codigo", "texto"}}
    result.update(id=item_id, code=code, text=text, normalized_text=normalize_text(text),
                  source_id=source_id, curriculum_id=source_id, uf=uf,
                  kind=kind,
                  editorial_note=" ".join(notes) or None, parent_id=None, evidence=evidence, positions=positions,
                  extraction_revision=REVISION, extraction_status="pending_documentary_review",
                  code_origin=code_origin)
    return result


def load_states(input_dir: Path, infantil_dir: Path | None = None,
                updates_dir: Path | None = None) -> tuple[list[dict], list[dict], list[dict]]:
    """Load EF and EM in every UF, plus available EI and optional PDF updates."""
    catalog = {}
    _load_sources(input_dir, catalog)
    if infantil_dir is not None:
        _load_sources(infantil_dir, catalog)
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
            if not rows:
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
            coverage.append({"uf": uf, "stage": stage, "component": None, "item_count": len(rows),
                             "source_ids": sorted(source_ids), "items_without_primary_source": missing_source,
                             "items_without_pdf_page": missing_page, "items_without_year": missing_year,
                             "items_without_component": missing_component,
                             "technical_verification": "processed", "ready": False, "reconciled": False,
                             "pending": ["Cobertura integral dos documentos e componentes ainda não aferida."]})
    for source in sources.values():
        stages = by_source[source["id"]]
        source["stages"] = sorted(stages)
        source["components"] = sorted(set().union(*stages.values()))
    return sorted(sources.values(), key=lambda s: s["id"]), items, coverage
