"""
Testes automatizados das regras de qualidade.

Responsável por verificar se as funções de validação
identificam corretamente as violações nos dados.
"""

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import MultiPolygon, Point, Polygon

from territorio_vivo.quality.rules import (
    check_completeness,
    check_crs,
    check_date_format,
    check_geometry_types,
    check_geometry_validity,
    check_positive_values,
    check_uniqueness,
)

def test_valid_geometries():
    """Verifica a aprovação de geometrias válidas."""

    gdf = gpd.GeoDataFrame(
        geometry=[
            Point(0, 0),
            Point(1, 1),
        ],
        crs="EPSG:4674",
    )

    result = check_geometry_validity(gdf)

    assert result["evaluated"] == 2
    assert result["violations"] == 0
    assert result["status"] == "PASS"


def test_missing_geometry():
    """Verifica a identificação de geometrias ausentes."""

    gdf = gpd.GeoDataFrame(
        geometry=[
            Point(0, 0),
            None,
        ],
        crs="EPSG:4674",
    )

    result = check_geometry_validity(gdf)

    assert result["evaluated"] == 2
    assert result["violations"] == 1
    assert result["status"] == "FAIL"


def test_empty_geometry():
    """Verifica a identificação de geometrias vazias."""

    gdf = gpd.GeoDataFrame(
        geometry=[Polygon()],
        crs="EPSG:4674",
    )

    result = check_geometry_validity(gdf)

    assert result["violations"] == 1
    assert result["status"] == "FAIL"


def test_invalid_geometry():
    """Verifica a identificação de geometrias inválidas."""

    polygon = Polygon([
        (0, 0),
        (1, 1),
        (1, 0),
        (0, 1),
    ])

    gdf = gpd.GeoDataFrame(
        geometry=[polygon],
        crs="EPSG:4674",
    )

    result = check_geometry_validity(gdf)

    assert result["violations"] == 1
    assert result["status"] == "FAIL"


def test_empty_dataset():
    """Verifica o comportamento sem registros avaliáveis."""

    gdf = gpd.GeoDataFrame(
        geometry=[],
        crs="EPSG:4674",
    )

    result = check_geometry_validity(gdf)

    assert result["evaluated"] == 0
    assert result["violations"] == 0
    assert result["status"] == "NOT_EVALUATED"


def test_unique_identifiers():
    """Verifica a aprovação de identificadores únicos."""

    df = pd.DataFrame({
        "codigo": [101, 102, 103]
    })

    result = check_uniqueness(df, "codigo")

    assert result["evaluated"] == 3
    assert result["violations"] == 0
    assert result["status"] == "PASS"

def test_duplicate_identifiers():
    """Contabiliza todos os registros duplicados."""

    df = pd.DataFrame({
        "codigo": [101, 102, 102, 103]
    })

    result = check_uniqueness(df, "codigo")

    assert result["evaluated"] == 4
    assert result["violations"] == 2
    assert result["compliance_pct"] == 50.0
    assert result["status"] == "FAIL"


def test_uniqueness_missing_column():
    """Verifica o tratamento de coluna inexistente."""

    df = pd.DataFrame({
        "nome": ["A", "B"]
    })

    with pytest.raises(KeyError):
        check_uniqueness(df, "codigo")


def test_uniqueness_empty_dataset():
    """Verifica o comportamento de uma base vazia."""

    df = pd.DataFrame({
        "codigo": []
    })

    result = check_uniqueness(df, "codigo")

    assert result["evaluated"] == 0
    assert result["violations"] == 0
    assert result["status"] == "NOT_EVALUATED"


def test_uniqueness_missing_values():
    """Garante que valores ausentes não sejam duplicidades."""

    df = pd.DataFrame({
        "codigo": [101, None, None, 102]
    })

    result = check_uniqueness(df, "codigo")

    assert result["evaluated"] == 2
    assert result["violations"] == 0
    assert result["status"] == "PASS"


def test_uniqueness_all_missing():
    """Verifica o cenário sem identificadores avaliáveis."""

    df = pd.DataFrame({
        "codigo": [None, None]
    })

    result = check_uniqueness(df, "codigo")

    assert result["evaluated"] == 0
    assert result["violations"] == 0
    assert result["status"] == "NOT_EVALUATED"

def test_complete_records():
    """Verifica a aprovação de registros completos."""

    df = pd.DataFrame({
        "codigo": [101, 102],
        "nome": ["Yanomami", "Kayapó"],
    })

    result = check_completeness(
        df, ["codigo", "nome"]
    )

    assert result["evaluated"] == 2
    assert result["violations"] == 0
    assert result["status"] == "PASS"


def test_incomplete_records():
    """Identifica registros com campos ausentes."""

    df = pd.DataFrame({
        "codigo": [101, None, 103],
        "nome": ["Yanomami", "Kayapó", None],
    })

    result = check_completeness(
        df, ["codigo", "nome"]
    )

    assert result["evaluated"] == 3
    assert result["violations"] == 2
    assert result["status"] == "FAIL"


def test_completeness_blank_strings():
    """Identifica textos vazios ou apenas com espaços."""

    df = pd.DataFrame({
        "nome": ["Yanomami", "", "   "],
    })

    result = check_completeness(df, ["nome"])

    assert result["evaluated"] == 3
    assert result["violations"] == 2
    assert result["status"] == "FAIL"


def test_completeness_multiple_missing_fields():
    """Contabiliza cada registro incompleto uma vez."""

    df = pd.DataFrame({
        "codigo": [101, None],
        "nome": ["Yanomami", None],
    })

    result = check_completeness(
        df, ["codigo", "nome"]
    )

    assert result["evaluated"] == 2
    assert result["violations"] == 1
    assert result["compliance_pct"] == 50.0


def test_completeness_zero_value():
    """Garante que zero não seja considerado ausente."""

    df = pd.DataFrame({
        "valor": [0, 10, 20],
    })

    result = check_completeness(df, ["valor"])

    assert result["violations"] == 0
    assert result["status"] == "PASS"


def test_completeness_missing_column():
    """Verifica o tratamento de colunas inexistentes."""

    df = pd.DataFrame({
        "nome": ["Yanomami"],
    })

    with pytest.raises(KeyError):
        check_completeness(
            df, ["codigo", "nome"]
        )


def test_completeness_empty_columns():
    """Rejeita avaliações sem colunas especificadas."""

    df = pd.DataFrame({
        "nome": ["Yanomami"],
    })

    with pytest.raises(ValueError):
        check_completeness(df, [])


def test_completeness_empty_dataset():
    """Verifica o comportamento de uma base vazia."""

    df = pd.DataFrame({
        "codigo": [],
        "nome": [],
    })

    result = check_completeness(
        df, ["codigo", "nome"]
    )

    assert result["evaluated"] == 0
    assert result["violations"] == 0
    assert result["status"] == "NOT_EVALUATED"

# ==========================================
# REUTILIZAÇÃO DA REGRA DE COMPLETUDE
# ==========================================

def test_completeness_custom_metadata():
    """Permite reutilizar a regra com outros metadados."""

    df = pd.DataFrame({
        "data": ["23/12/2026", None],
    })

    result = check_completeness(
        df,
        ["data"],
        rule_id="TV-DQ-006",
        severity="WARNING",
    )

    assert result["rule_id"] == "TV-DQ-006"
    assert result["severity"] == "WARNING"
    assert result["violations"] == 1
    assert result["status"] == "WARNING"


# ==========================================
# TV-DQ-004 — VALORES POSITIVOS
# ==========================================

def test_positive_values():
    """Aprova valores estritamente positivos."""

    df = pd.DataFrame({"area": [10, 20, 30]})

    result = check_positive_values(df, "area")

    assert result["evaluated"] == 3
    assert result["violations"] == 0
    assert result["status"] == "PASS"


@pytest.mark.parametrize(
    "value",
    [0, -10, None, "abc", float("inf"), float("-inf")],
)
def test_invalid_positive_value(value):
    """Identifica valores numéricos inadequados."""

    df = pd.DataFrame({"area": [10, value]})

    result = check_positive_values(df, "area")

    assert result["evaluated"] == 2
    assert result["violations"] == 1
    assert result["status"] == "WARNING"


def test_positive_values_missing_column():
    """Rejeita uma coluna inexistente."""

    with pytest.raises(KeyError):
        check_positive_values(pd.DataFrame(), "area")


def test_positive_values_empty_dataset():
    """Trata conjuntos de dados vazios."""

    df = pd.DataFrame({"area": []})

    result = check_positive_values(df, "area")

    assert result["evaluated"] == 0
    assert result["status"] == "NOT_EVALUATED"


# ==========================================
# TV-DQ-005 — SISTEMA DE REFERÊNCIA
# ==========================================

def test_expected_crs():
    """Aprova o CRS esperado."""

    gdf = gpd.GeoDataFrame(
        geometry=[Point(0, 0)],
        crs="EPSG:4674",
    )

    result = check_crs(gdf, "EPSG:4674")

    assert result["evaluated"] == 1
    assert result["violations"] == 0
    assert result["status"] == "PASS"


def test_unexpected_crs():
    """Identifica um CRS diferente do esperado."""

    gdf = gpd.GeoDataFrame(
        geometry=[Point(0, 0)],
        crs="EPSG:4326",
    )

    result = check_crs(gdf, "EPSG:4674")

    assert result["evaluated"] == 1
    assert result["violations"] == 1
    assert result["status"] == "FAIL"


def test_missing_crs():
    """Identifica a ausência de um CRS."""

    gdf = gpd.GeoDataFrame(
        geometry=[Point(0, 0)],
    )

    result = check_crs(gdf, "EPSG:4674")

    assert result["violations"] == 1
    assert result["status"] == "FAIL"


def test_crs_empty_dataset():
    """Avalia os metadados mesmo sem registros."""

    gdf = gpd.GeoDataFrame(
        geometry=[],
        crs="EPSG:4674",
    )

    result = check_crs(gdf, "EPSG:4674")

    assert result["evaluated"] == 1
    assert result["status"] == "PASS"


# ==========================================
# TV-DQ-007 — VALIDADE DAS DATAS
# ==========================================

def test_valid_dates():
    """Aprova datas interpretáveis no formato esperado."""

    df = pd.DataFrame({
        "data": ["23/12/2026", "29/02/2024"],
    })

    result = check_date_format(
        df, "data", "%d/%m/%Y"
    )

    assert result["evaluated"] == 2
    assert result["violations"] == 0
    assert result["status"] == "PASS"


@pytest.mark.parametrize(
    "value",
    ["31/02/2026", "2026-12-23", "abc", ""],
)
def test_invalid_dates(value):
    """Identifica datas inválidas ou incompatíveis."""

    df = pd.DataFrame({
        "data": ["23/12/2026", value],
    })

    result = check_date_format(
        df, "data", "%d/%m/%Y"
    )

    assert result["evaluated"] == 2
    assert result["violations"] == 1
    assert result["status"] == "WARNING"


def test_date_format_missing_values():
    """Desconsidera datas nulas nesta avaliação."""

    df = pd.DataFrame({
        "data": ["23/12/2026", None],
    })

    result = check_date_format(
        df, "data", "%d/%m/%Y"
    )

    assert result["evaluated"] == 1
    assert result["violations"] == 0
    assert result["status"] == "PASS"


def test_date_format_all_missing():
    """Trata a ausência de datas avaliáveis."""

    df = pd.DataFrame({"data": [None, None]})

    result = check_date_format(
        df, "data", "%d/%m/%Y"
    )

    assert result["evaluated"] == 0
    assert result["status"] == "NOT_EVALUATED"


def test_date_format_missing_column():
    """Rejeita uma coluna inexistente."""

    with pytest.raises(KeyError):
        check_date_format(
            pd.DataFrame(), "data", "%d/%m/%Y"
        )


# ==========================================
# TV-DQ-008 — TIPOS GEOMÉTRICOS
# ==========================================

def test_allowed_geometry_types():
    """Aprova polígonos e multipolígonos."""

    polygon = Polygon([
        (0, 0), (1, 0), (1, 1), (0, 1),
    ])

    gdf = gpd.GeoDataFrame(
        geometry=[
            polygon,
            MultiPolygon([polygon]),
        ],
        crs="EPSG:4674",
    )

    result = check_geometry_types(
        gdf, ["Polygon", "MultiPolygon"]
    )

    assert result["evaluated"] == 2
    assert result["violations"] == 0
    assert result["status"] == "PASS"


def test_unexpected_geometry_type():
    """Identifica tipos geométricos não permitidos."""

    gdf = gpd.GeoDataFrame(
        geometry=[Point(0, 0)],
        crs="EPSG:4674",
    )

    result = check_geometry_types(
        gdf, ["Polygon", "MultiPolygon"]
    )

    assert result["violations"] == 1
    assert result["status"] == "FAIL"


def test_geometry_types_missing_geometry():
    """Desconsidera geometrias ausentes."""

    gdf = gpd.GeoDataFrame(
        geometry=[Point(0, 0), None],
        crs="EPSG:4674",
    )

    result = check_geometry_types(gdf, ["Point"])

    assert result["evaluated"] == 1
    assert result["violations"] == 0
    assert result["status"] == "PASS"


def test_geometry_types_empty_dataset():
    """Trata conjuntos sem geometrias avaliáveis."""

    gdf = gpd.GeoDataFrame(
        geometry=[],
        crs="EPSG:4674",
    )

    result = check_geometry_types(gdf, ["Polygon"])

    assert result["evaluated"] == 0
    assert result["status"] == "NOT_EVALUATED"


def test_geometry_types_empty_allowed_types():
    """Rejeita uma lista vazia de tipos permitidos."""

    gdf = gpd.GeoDataFrame(
        geometry=[Point(0, 0)],
    )

    with pytest.raises(ValueError):
        check_geometry_types(gdf, [])