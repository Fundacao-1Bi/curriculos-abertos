"""Shared Python interpretation of documentary item kinds.

Keep these sets aligned with ``src/domain/item-kinds.ts``. A record's type is
not rewritten here; unknown and non-learning kinds remain preserved as context
and cannot satisfy a structured-learning scope.
"""
from __future__ import annotations


LEARNING_KINDS = frozenset({
    'habilidade', 'objetivo_aprendizagem', 'competencia_geral',
    'competencia_especifica', 'habilidade_ifa', 'habilidade_projeto_vida',
    'competencia_comum_ifa', 'competencia_geral_computacao', 'competencia',
    'competencia_profissional', 'competencia_geral_docente', 'capacidade',
    'aprendizagem_especifica', 'conjunto_capacidades_demonstradas',
    'objetivo_geral', 'objetivo_curso_especifico', 'habilidade_local_sem_codigo',
    'habilidade_componente', 'habilidade_componente_sem_codigo', 'habilidade_eixo',
    'habilidade_eixo_sem_codigo', 'sintese_aprendizagem',
})

DECORATIVE_KINDS = frozenset({
    'elemento_decorativo', 'brasao', 'logomarca', 'ornamento',
})


def documentary_role(item):
    """Return learning, decorative, or context without treating unknown as learning."""
    kind = item.get('kind')
    if kind in LEARNING_KINDS:
        return 'learning'
    if kind in DECORATIVE_KINDS:
        return 'decorative'
    return 'context'
