"""Import the attributed BNCC vocabularies and link state records to them."""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from pathlib import Path

REVISION = "bncc-vocabulario-v1"
UPSTREAM = "https://github.com/bncc-dev/bncc-dados/tree/9c268978efa2aa250834c6a9edb6074432752838/dados"
LICENSE = "https://creativecommons.org/licenses/by/4.0/"
STAGES = {"EI": "Educação Infantil", "EF": "Ensino Fundamental", "EM": "Ensino Médio"}

COMPONENTS = {
    "LP": "Língua Portuguesa", "MA": "Matemática", "CI": "Ciências", "GE": "Geografia",
    "HI": "História", "AR": "Arte", "EF": "Educação Física", "LI": "Língua Inglesa",
    "ER": "Ensino Religioso", "CO": "Computação", "EO": "O eu, o outro e o nós",
    "CG": "Corpo, gestos e movimentos", "TS": "Traços, sons, cores e formas",
    "ET": "Espaços, tempos, quantidades, relações e transformações",
}
AREAS = {
    "LGG": "Linguagens e suas Tecnologias", "LP": "Linguagens e suas Tecnologias",
    "MAT": "Matemática e suas Tecnologias", "CNT": "Ciências da Natureza e suas Tecnologias",
    "CHS": "Ciências Humanas e Sociais Aplicadas",
}

STATE_CODE_LINKS = {
    "inferred": ("crosswalk-of-state-capacity",
                 "Código atribuído por inferência à capacidade estadual no cruzamento de origem."),
    "collective_adoption": ("collective-vocabulary-adoption",
                            "A página estadual declara a adoção do conjunto de habilidades da BNCC deste componente."),
    "documentary_reference": ("documentary-code-reference",
                              "O código identifica a referência à BNCC citada junto ao objetivo estadual."),
}


def normalize_text(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text)
    return " ".join("".join(c for c in decomposed if not unicodedata.combining(c)).lower().split())


def wording_key(text: str) -> tuple[str, ...]:
    """Compare words in order, ignoring accents, case, spacing and punctuation."""
    return tuple(re.findall(r"[^\W_]+", normalize_text(text)))


def _editorial_association(item, national_by_code):
    association = item["associacao_bncc"]
    national_code = association["codigo"]
    target = national_by_code.get(national_code)
    if target is None or not any(p["stage"] == national_code[:2] for p in item["positions"]):
        raise ValueError(f"{item['id']}: referência nacional incompatível com a etapa")
    criterion = association["criterio"]
    if criterion == "texto_exato":
        assigned = national_code
        method = "df-matching-vocabulary-wording"
        scope = "Enunciados coincidentes após normalização de caixa, acentos, espaçamento e pontuação."
        if wording_key(item["text"]) != wording_key(target["text"]):
            raise ValueError(f"{item['id']}: redação diverge da referência nacional")
    elif criterion == "equivalencia":
        assigned = national_code + "DF"
        method = "df-editorial-equivalence"
        scope = association["justificativa"]
        if not isinstance(scope, str) or not scope.strip() or wording_key(item["text"]) == wording_key(target["text"]):
            raise ValueError(f"{item['id']}: equivalência exige redação distinta e justificativa")
    else:
        raise ValueError(f"{item['id']}: critério de associação desconhecido")
    if assigned != item["code"] and assigned not in item.get("code_aliases", []):
        raise ValueError(f"{item['id']}: código atribuído diverge da associação à BNCC")
    return target, method, scope


def _position(stage: str, code: str) -> dict:
    match = re.fullmatch(r"(EI|EF|EM)([0-9]{2})([A-Z]{2,3})[0-9]{2,3}", code)
    if not match or match[1] != stage:
        raise ValueError(f"Código incompatível com a etapa {stage}: {code!r}")
    block, subject = match[2], match[3]
    position = {"stage": stage, "position_origin": "national_code_convention"}
    if stage == "EI" and subject == "EF":
        position["component"] = "Escuta, fala, pensamento e imaginação"
    elif subject in COMPONENTS:
        position["component"] = COMPONENTS[subject]
    if stage == "EM" and subject in AREAS:
        position["area"] = AREAS[subject]
    if stage == "EF":
        first, last = int(block[0]) or int(block[1]), int(block[1])
        if 1 <= first <= last <= 9:
            position["years"] = list(range(first, last + 1))
            position["year_label"] = f"{first}º ano" if first == last else f"{first}º ao {last}º ano"
    return position


def _unique_codes(pairs):
    codes = {}
    for code, text in pairs:
        if code in codes:
            raise ValueError(f"Código nacional duplicado: {code!r}")
        codes[code] = text
    return codes


def load_bncc(input_dir: Path) -> tuple[list[dict], list[dict]]:
    """Read bncc-ei.json, bncc-ef.json and bncc-em.json from the given directory."""
    sources, items = [], []
    for stage, label in STAGES.items():
        path = input_dir / f"bncc-{stage.lower()}.json"
        data = path.read_bytes()
        vocabulary = json.loads(data, object_pairs_hook=_unique_codes)
        if not isinstance(vocabulary, dict) or not vocabulary:
            raise ValueError(f"Vocabulário vazio ou inválido em {path.name}")
        source_id = f"br-vocabulario-bncc-{stage.lower()}"
        components = set()
        for code, text in sorted(vocabulary.items()):
            if not isinstance(text, str) or not text.strip():
                raise ValueError(f"Enunciado ausente em {path.name} para {code!r}")
            position = _position(stage, code)
            if position.get("component"):
                components.add(position["component"])
            items.append({
                "id": f"br-bncc-{code}", "curriculum_id": source_id, "source_id": source_id,
                "uf": "BR", "code": code, "text": text, "normalized_text": normalize_text(text),
                "editorial_note": None, "kind": "objetivo_aprendizagem" if stage == "EI" else "habilidade",
                "parent_id": None, "positions": [position], "extraction_revision": REVISION,
                "evidence": [{"source_id": source_id, "page": None, "section": f"{path.name}#/{code}",
                              "excerpt": text}],
            })
        sources.append({
            "id": source_id, "uf": "BR", "title": f"Vocabulário da BNCC — {label}",
            "issuer": "bncc.dev (mantido pela Profy), a partir da BNCC e do complemento de Computação",
            "official_url": UPSTREAM, "artifact_url": None, "stages": [stage],
            "components": sorted(components), "document_type": "vocabulario_bncc",
            "normative_parts": [], "redistribution": f"Vocabulário adaptado de bncc.dev (Profy), CC BY 4.0. {LICENSE}",
            "status": "extracted", "sha256": hashlib.sha256(data).hexdigest(),
            "input_filename": path.name, "license_url": LICENSE,
        })
    return sources, items


def code_relations(national_items: list[dict], state_items: list[dict]) -> list[dict]:
    """Link matching vocabulary keys and explicitly documented editorial associations."""
    national_by_code = {item["code"]: item for item in national_items}
    if len(national_by_code) != len(national_items):
        raise ValueError("Chaves repetidas no vocabulário nacional")
    relations = []
    for item in state_items:
        if item["code"] is None:
            continue
        code_origin = item.get("code_origin")
        if "associacao_bncc" in item:
            target, method, scope = _editorial_association(item, national_by_code)
            origin = "interpretacao_editorial"
        elif (target := national_by_code.get(item["code"])) is None:
            continue
        elif code_origin in STATE_CODE_LINKS:
            origin = "interpretacao_editorial"
            method, scope = STATE_CODE_LINKS[code_origin]
        else:
            origin = "sugestao_automatica"
            method = "exact-vocabulary-code"
            scope = "O código do registro estadual coincide com a chave do vocabulário nacional."
        state_evidence = item["evidence"][0]
        if code_origin in ("collective_adoption", "documentary_reference"):
            documented = next((entry for entry in item["evidence"]
                               if entry.get("evidence_role") == code_origin), None)
            if documented is not None:
                state_evidence = documented
                origin = "regra_fonte" if code_origin == "collective_adoption" else "declaracao_fonte"
        relations.append({
            "id": f"bncc:{item['id']}:{target['code']}",
            "members": [{"item_id": item["id"], "role": "source", "scope": scope},
                        {"item_id": target["id"], "role": "target", "scope": "Referência do vocabulário nacional."}],
            "relation_type": "referencia_nacional",
            "origin": origin,
            "technical_validation_status": "exact_vocabulary_key",
            "pedagogical_review_status": "not_reviewed", "publication_status": "candidate_pending",
            "method": method, "scope": scope,
            "evidence": [state_evidence, target["evidence"][0]],
        })
    return relations
