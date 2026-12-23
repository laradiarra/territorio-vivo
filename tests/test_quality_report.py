"""
Testes automatizados da consolidação e do resumo
dos resultados de qualidade.
"""

import pytest

from territorio_vivo.quality.results import quality_result
from territorio_vivo.quality.report import (
    build_quality_report,
    summarize_quality,
)


EXPECTED_COLUMNS = [
    "rule_id",
    "dimension",
    "description",
    "severity",
    "evaluated",
    "violations",
    "compliance_pct",
    "status",
]


def make_result(
    rule_id,
    severity="ERROR",
    evaluated=10,
    violations=0,
):
    """Cria resultados artificiais para os testes."""

    return quality_result(
        rule_id=rule_id,
        dimension="Validity",
        description="Regra de teste",
        severity=severity,
        evaluated=evaluated,
        violations=violations,
    )


def test_build_quality_report():
    """Consolida resultados em uma estrutura tabular."""

    results = [
        make_result("R001"),
        make_result("R002", "WARNING", 10, 2),
    ]

    report = build_quality_report(results)

    assert report.shape == (2, 8)
    assert list(report.columns) == EXPECTED_COLUMNS
    assert report["rule_id"].tolist() == [
        "R001", "R002"
    ]


def test_report_duplicate_rule_ids():
    """Rejeita identificadores de regras duplicados."""

    results = [
        make_result("R001"),
        make_result("R001"),
    ]

    with pytest.raises(ValueError):
        build_quality_report(results)


def test_report_missing_fields():
    """Rejeita resultados incompletos."""

    result = make_result("R001")
    del result["severity"]

    with pytest.raises(ValueError):
        build_quality_report([result])


def test_empty_quality_report():
    """Preserva a estrutura de um relatório vazio."""

    report = build_quality_report([])

    assert report.empty
    assert list(report.columns) == EXPECTED_COLUMNS


def test_summarize_quality():
    """Contabiliza corretamente todos os status."""

    report = build_quality_report([
        make_result("R001"),
        make_result("R002", "WARNING", 10, 2),
        make_result("R003", "ERROR", 10, 3),
        make_result("R004", "ERROR", 0, 0),
    ])

    summary = summarize_quality(report)

    assert summary == {
        "total_rules": 4,
        "PASS": 1,
        "WARNING": 1,
        "FAIL": 1,
        "NOT_EVALUATED": 1,
    }


def test_summarize_empty_report():
    """Retorna contagens zeradas sem avaliações."""

    report = build_quality_report([])

    summary = summarize_quality(report)

    assert summary == {
        "total_rules": 0,
        "PASS": 0,
        "WARNING": 0,
        "FAIL": 0,
        "NOT_EVALUATED": 0,
    }