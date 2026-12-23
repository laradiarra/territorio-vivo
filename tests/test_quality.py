"""
Testes automatizados do módulo de qualidade.

Responsável por verificar a construção dos resultados
de qualidade e o cumprimento dos contratos das funções.
"""

import pytest

from territorio_vivo.quality.results import quality_result

@pytest.mark.parametrize(
    "severity, evaluated, violations, expected_status",
    [
        ("ERROR", 100, 0, "PASS"),
        ("WARNING", 100, 5, "WARNING"),
        ("ERROR", 100, 5, "FAIL"),
        ("ERROR", 0, 0, "NOT_EVALUATED"),
    ],
)
def test_quality_status(
    severity,
    evaluated,
    violations,
    expected_status,
):
    """Verifica os possíveis status de qualidade."""

    result = quality_result(
        rule_id="TV-DQ-TEST",
        dimension="Validity",
        description="Regra de teste",
        severity=severity,
        evaluated=evaluated,
        violations=violations,
    )

    assert result["status"] == expected_status


@pytest.mark.parametrize(
    "severity, evaluated, violations",
    [
        ("INVALID", 100, 0),
        ("ERROR", -1, 0),
        ("ERROR", 100, -1),
        ("ERROR", 100, 101),
    ],
)
def test_invalid_quality_parameters(
    severity,
    evaluated,
    violations,
):
    """Verifica a rejeição de parâmetros inválidos."""

    with pytest.raises(ValueError):
        quality_result(
            rule_id="TV-DQ-TEST",
            dimension="Validity",
            description="Regra de teste",
            severity=severity,
            evaluated=evaluated,
            violations=violations,
        )


def test_quality_compliance():
    """Verifica o cálculo percentual de conformidade."""

    result = quality_result(
        rule_id="TV-DQ-TEST",
        dimension="Completeness",
        description="Regra de teste",
        severity="WARNING",
        evaluated=100,
        violations=7,
    )

    assert result["compliance_pct"] == pytest.approx(93.0)


def test_quality_without_evaluations():
    """Verifica a ausência de percentual sem avaliações."""

    result = quality_result(
        rule_id="TV-DQ-TEST",
        dimension="Validity",
        description="Regra de teste",
        severity="ERROR",
        evaluated=0,
        violations=0,
    )

    assert result["compliance_pct"] is None