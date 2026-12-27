"""
Testes automatizados da política de aprovação
do Quality Gate.
"""

import pandas as pd
import pytest

from territorio_vivo.quality.gate import (
    QualityGateError,
    evaluate_quality_gate,
    enforce_quality_gate,
)
from territorio_vivo.quality.territorio import (
    REQUIRED_RULE_IDS,
    validate_terras_indigenas,
)


def make_report(severity, status):
    """Cria um relatório mínimo para avaliar a política."""

    return pd.DataFrame({
        "rule_id": ["R001"],
        "severity": [severity],
        "status": [status],
    })


@pytest.mark.parametrize(
    "severity, status, expected",
    [
        ("ERROR", "PASS", True),
        ("ERROR", "FAIL", False),
        ("ERROR", "NOT_EVALUATED", False),
        ("WARNING", "PASS", True),
        ("WARNING", "WARNING", True),
        ("WARNING", "NOT_EVALUATED", True),
    ],
)
def test_quality_gate_policy(
    severity, status, expected
):
    """Verifica as condições da política de aprovação."""

    report = make_report(severity, status)

    assert evaluate_quality_gate(report) is expected


def test_quality_gate_mixed_results():
    """Bloqueia quando existe uma falha crítica."""

    report = pd.DataFrame({
        "rule_id": ["R001", "R002", "R003"],
        "severity": ["ERROR", "WARNING", "ERROR"],
        "status": ["PASS", "WARNING", "FAIL"],
    })

    assert evaluate_quality_gate(report) is False


def test_quality_gate_empty_report():
    """Bloqueia o processamento sem avaliações."""

    report = pd.DataFrame(
        columns=["rule_id", "severity", "status"]
    )

    assert evaluate_quality_gate(report) is False


def test_quality_gate_invalid_status():
    """Bloqueia resultados com status desconhecidos."""

    report = make_report("ERROR", "UNKNOWN")

    assert evaluate_quality_gate(report) is False


def test_quality_gate_invalid_severity():
    """Bloqueia resultados com severidade desconhecida."""

    report = make_report("UNKNOWN", "PASS")

    assert evaluate_quality_gate(report) is False


def test_quality_gate_inconsistent_result():
    """Bloqueia combinações inconsistentes de metadados."""

    report = make_report("ERROR", "WARNING")

    assert evaluate_quality_gate(report) is False


def test_enforce_quality_gate_approved():
    """Permite continuar quando o relatório é aprovado."""

    report = make_report("ERROR", "PASS")

    assert enforce_quality_gate(report) is None


def test_enforce_quality_gate_rejected():
    """Interrompe o processamento quando reprovado."""

    report = make_report("ERROR", "FAIL")

    with pytest.raises(QualityGateError):
        enforce_quality_gate(report)


def test_quality_gate_required_rules():
    """Reprova quando falta uma regra exigida pelo perfil."""

    report = make_report("ERROR", "PASS")

    assert evaluate_quality_gate(report, {"R001"}) is True
    assert evaluate_quality_gate(report, {"R001", "R002"}) is False

    with pytest.raises(QualityGateError):
        enforce_quality_gate(report, {"R001", "R002"})


def test_required_rules_do_not_override_failures():
    """Mantém a reprovação de um relatório completo com falha."""

    report = make_report("ERROR", "FAIL")

    assert evaluate_quality_gate(report, {"R001"}) is False


def test_funai_profile_produces_required_rules(raw_tis):
    """Mantém o perfil da Funai alinhado às regras exigidas."""

    report = validate_terras_indigenas(raw_tis)

    assert set(report["rule_id"]) == REQUIRED_RULE_IDS
    assert len(REQUIRED_RULE_IDS) == 8


@pytest.mark.parametrize("rule_id", sorted(REQUIRED_RULE_IDS))
def test_funai_gate_rejects_each_missing_rule(raw_tis, rule_id):
    """Reprova o perfil da Funai sem qualquer uma das oito regras."""

    report = validate_terras_indigenas(raw_tis)
    incomplete = report[report["rule_id"] != rule_id]

    assert evaluate_quality_gate(report, REQUIRED_RULE_IDS) is True
    assert evaluate_quality_gate(incomplete, REQUIRED_RULE_IDS) is False
