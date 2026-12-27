"""Testa os contratos da transformação Silver da PoC 001."""

import pandas as pd
import pytest
from geopandas.testing import assert_geodataframe_equal
from shapely.geometry import box

from territorio_vivo.processing.transform import (
    SILVER_COLUMNS, map_boolean, transform_terras_indigenas,
    upper_iqr_limit, validate_silver,
)


def test_schema_and_source_preservation(raw_tis):
    before = raw_tis.copy(deep=True)
    result = transform_terras_indigenas(raw_tis)
    assert list(result.columns) == SILVER_COLUMNS
    assert len(result.columns) == 32
    assert len(result) == len(raw_tis)
    assert_geodataframe_equal(raw_tis, before)


def test_text_and_identifiers(raw_tis):
    result = transform_terras_indigenas(raw_tis)
    assert result["nome_ti"].tolist() == ["Terra A", "Terra B", "Terra C"]
    assert result["codigo_ti"].tolist() == ["101", "102", "103"]
    assert result["codigo_unidade_administrativa"].iloc[0] == "30202000000"
    assert result["situacao_reestudo"].iloc[0] == "principal"
    assert pd.isna(result["situacao_reestudo"].iloc[1])


def test_boolean_mapping_and_null():
    result = map_boolean(pd.Series(["Sim", "Não", None]), {"Sim": True, "Não": False})
    assert str(result.dtype) == "boolean"
    assert bool(result.iloc[0])
    assert not bool(result.iloc[1])
    assert pd.isna(result.iloc[2])


def test_boolean_mapping_unknown_value():
    with pytest.raises(ValueError, match="não reconhecidos"):
        map_boolean(pd.Series(["Desconhecido"]), {"Sim": True})


def test_dates_and_metadata(raw_tis):
    date = pd.Timestamp("2026-12-27T12:00:00Z")
    result = transform_terras_indigenas(raw_tis, processed_at=date)
    assert result["data_atualizacao_fonte"].iloc[0] == pd.Timestamp("2023-09-05")
    assert pd.isna(result["data_atualizacao_fonte"].iloc[1])
    assert result["flag_data_ausente"].tolist() == [False, True, False]
    assert result["data_processamento"].eq(date).all()
    assert result["fonte"].eq("FUNAI").all()
    assert result["versao_schema"].eq("0.1.0").all()


def test_invalid_date_becomes_missing(raw_tis):
    raw_tis.loc[0, "data_atual"] = "31/02/2025"
    result = transform_terras_indigenas(raw_tis)
    assert pd.isna(result.loc[0, "data_atualizacao_fonte"])
    assert result.loc[0, "flag_data_ausente"]


def test_geometry_and_area(raw_tis):
    result = transform_terras_indigenas(raw_tis)
    assert result.crs == raw_tis.crs
    assert result.geom_type.eq("MultiPolygon").all()
    assert result.geometry.geom_equals(raw_tis.geometry).all()
    assert result["area_calculada_ha"].gt(0).all()


def test_area_differences(raw_tis):
    result = transform_terras_indigenas(raw_tis)
    row = result.iloc[0]
    expected = (row["area_calculada_ha"] - 100) / 100 * 100
    assert row["area_informada"] == 100
    assert row["diferenca_area_pct"] == pytest.approx(expected)
    assert row["diferenca_absoluta_pct"] == pytest.approx(abs(expected))
    assert bool(row["flag_divergencia_area"]) == (abs(expected) > 20)


@pytest.mark.parametrize("value", [0.0, -3.0, float("nan"), float("inf")])
def test_noncomparable_area(raw_tis, value):
    raw_tis.loc[0, "superficie"] = value
    result = transform_terras_indigenas(raw_tis)
    assert bool(result.loc[0, "flag_area_zerada"]) == (value == 0)
    assert pd.isna(result.loc[0, "diferenca_area_pct"])
    assert pd.isna(result.loc[0, "flag_divergencia_area"])
    assert pd.isna(result.loc[0, "flag_outlier_area"])


def test_iqr_limit():
    assert upper_iqr_limit(pd.Series([1.0, 2.0, 3.0, 4.0])) == pytest.approx(5.5)
    assert upper_iqr_limit(pd.Series([float("nan")])) is None


def test_no_comparable_areas(raw_tis):
    raw_tis["superficie"] = 0.0
    result = transform_terras_indigenas(raw_tis)
    assert result["flag_outlier_area"].isna().all()


def test_missing_column(raw_tis):
    with pytest.raises(KeyError, match="Colunas ausentes"):
        transform_terras_indigenas(raw_tis.drop(columns="terrai_nom"))


def test_wrong_crs(raw_tis):
    with pytest.raises(ValueError, match="CRS"):
        transform_terras_indigenas(raw_tis.to_crs(3857))


def test_silver_validated(raw_tis):
    validate_silver(raw_tis, transform_terras_indigenas(raw_tis))


def test_silver_rejects_removed_record(raw_tis):
    result = transform_terras_indigenas(raw_tis)
    with pytest.raises(ValueError, match="Quantidade"):
        validate_silver(raw_tis, result.iloc[:-1])


def test_silver_rejects_changed_identifier(raw_tis):
    result = transform_terras_indigenas(raw_tis)
    result.loc[0, "codigo_ti"] = "999"
    with pytest.raises(ValueError, match="Identificadores"):
        validate_silver(raw_tis, result)


def test_silver_rejects_changed_limits(raw_tis):
    result = transform_terras_indigenas(raw_tis)
    from territorio_vivo.processing.geometry import to_multipolygon
    result.loc[0, "geometry"] = to_multipolygon(box(-70, -3, -69, -2))
    with pytest.raises(ValueError, match="Limites"):
        validate_silver(raw_tis, result)


def test_silver_rejects_nonpositive_calculated_area(raw_tis):
    result = transform_terras_indigenas(raw_tis)
    result.loc[0, "area_calculada_ha"] = 0
    with pytest.raises(ValueError, match="Áreas calculadas"):
        validate_silver(raw_tis, result)
