"""Aplica a política de aprovação, sem executar regras ou persistir dados."""
from collections.abc import Collection

import pandas as pd


class QualityGateError(RuntimeError):
    """Indica que os critérios de qualidade impediram o processamento."""


def evaluate_quality_gate(
    report: pd.DataFrame,
    required_rules: Collection[str] = (),
) -> bool:
    """Aprova somente relatórios não vazios com combinações permitidas.

    Cada perfil de qualidade pode informar em required_rules os
    identificadores que precisam constar no relatório.
    """
    required = {"rule_id", "severity", "status"}
    if report.empty or not required.issubset(report.columns):
        return False
    if report["rule_id"].isna().any() or report["rule_id"].duplicated().any():
        return False
    if not set(required_rules).issubset(report["rule_id"]):
        return False
    # Regras críticas precisam passar; avisos podem ser tolerados.
    critical_ok = report["severity"].eq("ERROR") & report["status"].eq("PASS")
    warning_ok = report["severity"].eq("WARNING") & report["status"].isin(
        ["PASS", "WARNING", "NOT_EVALUATED"]
    )
    return bool((critical_ok | warning_ok).fillna(False).all())


def enforce_quality_gate(
    report: pd.DataFrame,
    required_rules: Collection[str] = (),
) -> None:
    """Interrompe o processamento quando a política não é atendida."""
    if not evaluate_quality_gate(report, required_rules):
        raise QualityGateError("Relatório reprovado pelo Quality Gate.")
