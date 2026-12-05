"""Projeção funcional única; nenhuma regra de elegibilidade na UI."""
from .timekeeping import format_utc


def report_rows(summary):
    definitions=summary["definitions"]
    scripts=summary["sql"]
    return [
        ("Carga",summary["load_id"]),
        ("Ambiente de origem",summary["origin"]),
        ("Ambiente de destino",summary["destination"]),
        ("Criação (São Paulo)",format_utc(summary["created_utc"])),
        ("Cobertura global","INDETERMINADA — papéis e dialeto não confirmados"),
        ("Definitions selecionadas",sum(definitions.values())),
        ("Definitions processadas",definitions.get("SUCCEEDED",0)),
        ("Definitions com falha / canceladas",definitions.get("FAILED",0)+definitions.get("CANCELLED",0)),
        ("Scripts selecionados",sum(scripts.values())),
        ("Scripts analisados / indeterminados",scripts.get("INDETERMINATE",0)),
        ("Scripts não suportados",scripts.get("UNSUPPORTED",0)),
        ("Scripts com falha / cancelados",scripts.get("FAILED",0)+scripts.get("CANCELLED",0)),
        ("Blocos identificados",summary["blocks"]),
        ("Pares UUID observados (não confirmados)",summary["observed_pairs"]),
        ("Blocos com forma recuperada",sum(summary.get("observed_shape_reviews",{}).values())),
        ("Candidatos estruturais para revisão",summary.get("observed_shape_reviews",{}).get("STRUCTURAL_CANDIDATE_REVIEW_REQUIRED",0)),
        ("Candidatos confirmados",summary["confirmed_candidates"]),
        ("Geração .sql","BLOQUEADA — gate de evidência, codec e aprovação pendentes"),
    ]
