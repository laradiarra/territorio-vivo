"""Consolida e resume avaliações, sem executar regras ou controlar o pipeline."""
import pandas as pd

REPORT_COLUMNS = [
    "rule_id", "dimension", "description", "severity", "evaluated",
    "violations", "compliance_pct", "status",
]
STATUSES = ("PASS", "WARNING", "FAIL", "NOT_EVALUATED")


def build_quality_report(results: list[dict]) -> pd.DataFrame:
    """Consolida resultados, rejeitando campos ausentes e IDs duplicados."""
    # Valida cada resultado antes de construir a tabela.
    for result in results:
        missing = set(REPORT_COLUMNS) - result.keys()
        if missing:
            raise ValueError(f"Campos ausentes: {sorted(missing)}")
    report = pd.DataFrame(results, columns=REPORT_COLUMNS)
    if report["rule_id"].isna().any() or report["rule_id"].duplicated().any():
        raise ValueError("Identificadores ausentes ou duplicados.")
    return report


def summarize_quality(report: pd.DataFrame) -> dict:
    """Conta regras por status, incluindo categorias sem ocorrências."""
    if not report["status"].isin(STATUSES).all():
        raise ValueError("Status de qualidade desconhecido.")
    counts = report["status"].value_counts()
    return {"total_rules": len(report), **{
        status: int(counts.get(status, 0)) for status in STATUSES
    }}
