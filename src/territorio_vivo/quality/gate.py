"""Aplica a política de aprovação, sem executar regras ou persistir dados."""
import pandas as pd


class QualityGateError(RuntimeError):
    """Indica que os critérios de qualidade impediram o processamento."""


def evaluate_quality_gate(report: pd.DataFrame) -> bool:
    """Aprova somente relatórios não vazios com combinações permitidas."""
    required = {"rule_id", "severity", "status"}
    if report.empty or not required.issubset(report.columns):
        return False
    if report["rule_id"].isna().any() or report["rule_id"].duplicated().any():
        return False
    # Regras críticas precisam passar; avisos podem ser tolerados.
    critical_ok = report["severity"].eq("ERROR") & report["status"].eq("PASS")
    warning_ok = report["severity"].eq("WARNING") & report["status"].isin(
        ["PASS", "WARNING", "NOT_EVALUATED"]
    )
    return bool((critical_ok | warning_ok).fillna(False).all())


def enforce_quality_gate(report: pd.DataFrame) -> None:
    """Interrompe o processamento quando a política não é atendida."""
    if not evaluate_quality_gate(report):
        raise QualityGateError("Relatório reprovado pelo Quality Gate.")
