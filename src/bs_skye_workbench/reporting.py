"""Projeção funcional única; nenhuma regra de elegibilidade na UI."""
from .timekeeping import format_utc


def report_rows(summary):
    definitions=summary["definitions"]
    scripts=summary["sql"]
    lot=summary.get("lot")
    return [
        ("Carga",summary["load_id"]),
        ("Lote de Definitions",f"{lot[1]} · revisão {lot[2]} (ID {lot[0]})" if lot else "Carga combinada sem lote reutilizável"),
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
        ("Sem default direto (ignorar)",summary.get("observed_shape_reviews",{}).get("DEFAULT_ABSENT_IGNORED",0)),
        ("Default vazio (ignorar)",summary.get("observed_shape_reviews",{}).get("DEFAULT_EMPTY_IGNORED",0)),
        ("Blocos com possíveis expressões Skye",summary.get("expression_alert_blocks",0)),
        ("Blocos sem classificação funcional registrada",summary["blocks"]-summary.get("functional_blocks",0)),
        ("Candidatos confirmados",summary["confirmed_candidates"]),
        ("Geração .sql","BLOQUEADA — gate de evidência, codec e aprovação pendentes"),
    ]
