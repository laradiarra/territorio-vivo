"""Sobreposição calculada entre territórios, consistência da publicação e proteções de entrada."""

import hashlib
import json
import sys
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import MultiPolygon, box

from territorio_vivo.alertas_desmatamento.contrato import GOLD_FILES, GOLD_REPORT
from territorio_vivo.alertas_desmatamento.pipeline import run_pipeline
from territorio_vivo.hidrografia.silver import build_silver
from territorio_vivo.processing.zonas import sobreposicao_outras_tis
from territorio_vivo.quality.errors import QualityError
from test_alertas_desmatamento import (  # noqa: F401
    ANALISE, SOBREPOSTO_A, SOBREPOSTO_B, TI, _ha, insumos,
)

VIZINHA = box(-45.939, -3.060, -45.930, -3.040)  # sobre o lado leste do entorno de TI
FARPA = box(-45.96001, -3.050, -45.96000, -3.049)  # menos de 1 ha: ruído de limite


def _territorios(caminho: Path, extras: dict) -> Path:
    itens = {"101": ("Sintética", TI), **extras}
    gpd.GeoDataFrame(
        {
            "codigo_ti": pd.array(list(itens), dtype="string"),
            "nome_ti": [nome for nome, _ in itens.values()],
        },
        geometry=[MultiPolygon([geometria]) for _, geometria in itens.values()],
        crs="EPSG:4674",
    ).to_parquet(caminho, index=False)
    return caminho


def test_sobreposicao_mede_somente_outras_tis_acima_do_ruido(tmp_path):
    caminho = _territorios(tmp_path / "ti.parquet", {"202": ("Vizinha", VIZINHA), "303": ("Farpa", FARPA)})
    entorno = box(-45.969, -3.069, -45.931, -3.031).difference(TI)

    resumo, uniao = sobreposicao_outras_tis(caminho, "101", entorno, "EPSG:4674")

    esperado = _ha(VIZINHA.intersection(entorno))
    assert [t["codigo_ti"] for t in resumo["territorios"]] == ["202"]
    assert resumo["area_ha"] == pytest.approx(esperado, rel=1e-6)
    assert resumo["percentual_entorno"] == pytest.approx(esperado / _ha(entorno) * 100, rel=1e-6)
    assert uniao.area / 10_000 == pytest.approx(esperado, rel=1e-6)


def test_gold_de_alertas_registra_sobreposicao_e_hash_dos_produtos(insumos):  # noqa: F811
    _territorios(insumos["ti_path"], {"202": ("Vizinha", VIZINHA)})
    run_pipeline(**insumos)
    pasta = insumos["gold_dir"] / ANALISE
    relatorio = json.loads((pasta / GOLD_REPORT).read_text(encoding="utf-8"))

    sobreposicao = relatorio["sobreposicao_entorno"]
    assert [t["nome_ti"] for t in sobreposicao["territorios"]] == ["Vizinha"]
    assert sobreposicao["intersecoes"] == 2
    assert sobreposicao["area_intersecoes_ha"] == pytest.approx(
        _ha(SOBREPOSTO_A) + _ha(SOBREPOSTO_B), rel=1e-4
    )
    assert relatorio["produtos"] == {
        nome: hashlib.sha256((pasta / nome).read_bytes()).hexdigest() for nome in GOLD_FILES
    }


def test_geopackage_disfarcado_e_recusado_antes_da_leitura(tmp_path):
    falso = tmp_path / "bho.gpkg"
    falso.write_text("<OGRVRTDataSource/>", encoding="utf-8")

    with pytest.raises(QualityError, match="GeoPackage"):
        build_silver(falso, tmp_path / "saida.parquet")

    assert not (tmp_path / "saida.parquet").exists()


@pytest.fixture
def ui_comum():
    pytest.importorskip("streamlit", reason="Streamlit é opcional; necessário apenas para a dashboard")
    pasta = str(Path(__file__).resolve().parents[1] / "dashboards")
    sys.path.insert(0, pasta)
    try:
        import ui_comum as modulo
        yield modulo
    finally:
        sys.path.remove(pasta)


def test_avisa_publicacao_incompleta_e_limite_alterado(tmp_path, ui_comum):
    produto, limite = tmp_path / "produto.bin", tmp_path / "terras.parquet"
    produto.write_bytes(b"novo")
    limite.write_bytes(b"limite")
    sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()  # noqa: E731
    relatorio = {
        "produtos": {produto.name: sha(produto)},
        "fontes": [{"path": str(limite), "sha256": sha(limite)}],
    }
    assert ui_comum.avisos_de_consistencia(tmp_path, relatorio, limite) == []
    assert ui_comum.avisos_de_consistencia(tmp_path, {}, limite) == []

    produto.write_bytes(b"de outra execucao")
    limite.write_bytes(b"limite revisado")
    avisos = ui_comum.avisos_de_consistencia(tmp_path, relatorio, limite)
    assert "produto.bin" in avisos[0] and "limites territoriais" in avisos[1]


def test_csv_nao_exporta_texto_executavel_como_formula(ui_comum):
    original = pd.DataFrame({"nome": ["=1+1", "@cmd", "Alto Turiaçu", None], "variacao": [-1.5, 2.0, 0.0, 3.0]})

    saida = ui_comum.neutralizar_formulas(original)

    assert saida["nome"].tolist()[:3] == ["'=1+1", "'@cmd", "Alto Turiaçu"]
    assert saida["variacao"].tolist() == original["variacao"].tolist()
    assert original["nome"].iloc[0] == "=1+1"
