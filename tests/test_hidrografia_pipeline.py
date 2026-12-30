"""Integração entre a PoC 001, a BHO6 sintética e os três produtos Gold."""

import hashlib
import json

import geopandas as gpd
import pandas as pd
import pyogrio
import pytest
from shapely.geometry import LineString

from territorio_vivo import pipeline as territorio
from territorio_vivo.hidrografia import pipeline as hidro
from territorio_vivo.quality.errors import QualityError


@pytest.fixture
def insumos(tmp_path, raw_tis):
    shp = tmp_path / "funai" / "tis.shp"
    shp.parent.mkdir()
    pyogrio.write_dataframe(raw_tis, shp, encoding="Windows-1252")
    ti_path = tmp_path / "territorio" / "terras_indigenas.parquet"
    territorio.run_pipeline(shp, ti_path)

    lines = gpd.GeoDataFrame({
        "drn_pk": [1, 2, 3, 4],
        "cotrecho": [11, 12, 13, 14],
        "cocursodag": ["001", "002", "003", "004"],
        "cobacia": ["0011", "0022", "0033", "0044"],
        "noriocomp": ["Rio de teste", "NULL", "Costa", "Fora"],
        "nooriginal": [None, None, None, None],
        "nucomptrec": [4.0] * 4,
        "nustrahler": [2, 1, None, 1],
        "dedominial": ["Estadual", "Estadual", "Linha de Costa", "Estadual"],
        "dsversao": ["teste"] * 4,
    }, geometry=[
        LineString([(-60.01, -2.995), (-59.98, -2.995)]),
        LineString([(-61.0, -2.995), (-60.99, -2.995)]),
        LineString([(-62.0, -2.995), (-61.99, -2.995)]),
        LineString([(-63.0, -2.995), (-62.99, -2.995)]),
    ], crs=4674)
    raw = tmp_path / "bho.gpkg"
    pyogrio.write_dataframe(lines, raw, layer=hidro.LAYER)
    return raw, ti_path, tmp_path / "silver" / "trechos.parquet", tmp_path / "gold"


def test_pipeline_completo_integrado_a_poc001(insumos):
    raw, ti, silver, gold = insumos
    before = ti.read_bytes()
    report = hidro.run_pipeline(*insumos, batch_size=2, hash_inputs=True)
    assert report["status"] == "CONCLUIDO"
    assert report["silver"]["rows"] == 4
    assert report["silver"]["coastline_rows"] == 1
    assert report["fontes"][0]["sha256"] == hashlib.sha256(raw.read_bytes()).hexdigest()
    assert ti.read_bytes() == before
    assert silver.exists()

    detail = gpd.read_parquet(gold / hidro.GOLD_FILES[0])
    indicators = pd.read_parquet(gold / hidro.GOLD_FILES[1])
    names = pd.read_parquet(gold / hidro.GOLD_FILES[2])
    assert set(detail.cotrecho) == {11, 12}
    assert len(detail) == 2
    assert len(indicators) == 3
    by_ti = indicators.set_index("codigo_ti")
    assert by_ti.loc["103", "qtd_trechos"] == 0
    assert by_ti.loc["101", "qtd_trechos_nomeados"] == 1
    assert pd.isna(by_ti.loc["103", "percentual_extensao_nomeada"])
    assert names["nome_hidrografico"].tolist() == ["Rio de teste"]
    assert json.loads((gold / hidro.GOLD_REPORT).read_text(encoding="utf-8")) == report


def test_gold_pode_ser_reexecutada_sem_raw(insumos):
    raw, ti, silver, gold = insumos
    hidro.run_pipeline(*insumos, stage="silver")
    raw.unlink()
    result = hidro.run_pipeline(*insumos, stage="gold")
    assert "silver" not in result and "gold" in result
    assert all((gold / filename).is_file() for filename in hidro.GOLD_FILES)


def test_falha_na_gold_nao_substitui_saidas_existentes(insumos, monkeypatch):
    hidro.run_pipeline(*insumos)
    raw, ti, silver, gold = insumos
    paths = [silver, silver.with_name(hidro.SILVER_REPORT)] + [
        gold / name for name in (*hidro.GOLD_FILES, hidro.GOLD_REPORT)
    ]
    original = {p: p.read_bytes() for p in paths}

    def invalid_gold(*args, **kwargs):
        raise QualityError("falha após Silver")

    monkeypatch.setattr(hidro, "build_gold", invalid_gold)
    with pytest.raises(QualityError):
        hidro.run_pipeline(*insumos)
    assert original == {p: p.read_bytes() for p in paths}
    assert not list(gold.glob(".hidrografia-*"))


def test_protege_entradas(insumos):
    raw, ti, silver, gold = insumos
    before = raw.read_bytes()
    with pytest.raises(ValueError, match="colide"):
        hidro.run_pipeline(raw, ti, raw, gold)
    assert raw.read_bytes() == before


def test_detecta_mudanca_na_fonte_e_nao_publica(insumos, monkeypatch):
    raw, ti, silver, gold = insumos
    actual = hidro.build_silver

    def changed(*args, **kwargs):
        result = actual(*args, **kwargs)
        with raw.open("ab") as stream:
            stream.write(b"alteracao")
        return result

    monkeypatch.setattr(hidro, "build_silver", changed)
    with pytest.raises(ValueError, match="alterada"):
        hidro.run_pipeline(*insumos, stage="silver")
    assert not silver.exists()
