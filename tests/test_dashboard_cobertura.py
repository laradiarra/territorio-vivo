"""Aba de uso e cobertura da terra, sobre a Gold produzida com dados sintéticos."""

import base64
import hashlib
import io
import json
import sys

import pandas as pd
import pytest
import rasterio

pytest.importorskip("streamlit", reason="Streamlit é opcional; necessário apenas para a dashboard")

from PIL import Image  # noqa: E402

from territorio_vivo.cobertura_terra.contrato import (  # noqa: E402
    COBERTURA_FILE,
    INDICADORES_FILE,
    MAPA_FILE,
    TRANSICOES_FILE,
)
from territorio_vivo.cobertura_terra.pipeline import run_pipeline  # noqa: E402
from test_cobertura_terra import ANALISE, _classes, _gravar, insumos  # noqa: E402, F401
from test_dashboard_hidrografia import APP, _run, project  # noqa: E402, F401


def _publicar(project, insumos, **parametros):
    silver = project / "data/silver/cobertura_terra"
    gold = project / "data/gold/cobertura_terra"
    run_pipeline(**{**insumos, "silver_dir": silver, "gold_dir": gold}, **parametros)
    return gold / ANALISE


@pytest.fixture
def pasta(project, insumos):  # noqa: F811
    return _publicar(project, insumos)


@pytest.fixture
def paineis(monkeypatch):
    monkeypatch.syspath_prepend(str(APP.parent))
    import mapa_cobertura
    import painel_cobertura

    yield painel_cobertura, mapa_cobertura
    for nome in ("painel_cobertura", "mapa_cobertura", "ui_comum"):
        sys.modules.pop(nome, None)


def _decks(app):
    return [json.loads(chart.proto.json) for chart in app.get("deck_gl_json_chart")]


def _mapa(app):
    return next(d for d in _decks(app) if d["layers"][0]["@@type"] == "BitmapLayer")


def _pixels(camada):
    dados = base64.b64decode(camada["image"].split(",", 1)[1])
    return Image.open(io.BytesIO(dados)).convert("RGBA")


def _metricas(app):
    return [(m.label, m.value) for m in app.metric]


def test_sem_gold_a_aba_orienta_e_o_restante_funciona(project):  # noqa: F811
    app = _run(project)
    assert any("territorio_vivo.cobertura_terra" in i.value for i in app.info)
    assert "Uso e cobertura da terra" in [t.label for t in app.tabs]
    assert "Trechos mapeados" in dict(_metricas(app))


def test_identificacao_e_indicadores_vem_da_gold(project, pasta):  # noqa: F811
    app = _run(project)
    metricas = _metricas(app)
    assert ("Código da TI", "101") in metricas
    assert ("Coleção MapBiomas", "Coleção 11") in metricas
    assert ("Anos analisados", "2000 × 2025") in metricas
    assert ("Entorno (buffer)", "1,0 km") in metricas
    assert [v for r, v in metricas if r == "Classe alterada"][0] == "55,00%"
    assert not app.warning

    # Um valor alterado na Gold aparece na tela: a interface não recalcula.
    tabela = pd.read_parquet(pasta / INDICADORES_FILE)
    tabela.loc[tabela["zona"] == "interior", "percentual_area_alterada"] = 12.34
    tabela.to_parquet(pasta / INDICADORES_FILE, index=False)
    app.run()
    assert ("Classe alterada", "12,34%") in _metricas(app)


def test_avisos_de_interpretacao(project, pasta, paineis):  # noqa: F811
    painel, _ = paineis
    app = _run(project)
    textos = " ".join(i.value for i in app.info) + " ".join(c.value for c in app.caption)
    assert "pode incluir outras terras indígenas" in textos
    assert "não comprova conservação" in textos
    assert "27%" not in textos  # o número vale somente para o caso estudado
    assert "27%" in painel.aviso_entorno("1501", 10_000)
    assert "27%" not in painel.aviso_entorno("1501", 5_000)


def test_graficos_usam_a_legenda_e_a_matriz_reflete_a_gold(project, pasta):  # noqa: F811
    app = _run(project)
    especificacoes = [json.loads(c.proto.spec) for c in app.get("vega_lite_chart")]
    escala = next(
        s["encoding"]["color"]["scale"] for s in especificacoes
        if s.get("encoding", {}).get("color", {}).get("field") == "classe"
    )
    assert dict(zip(escala["domain"], escala["range"]))["Pastagem"] == "#edde8e"

    origem_destino = next(t.value for t in app.dataframe if t.value.index.name == "Origem")
    gold = pd.read_parquet(pasta / TRANSICOES_FILE)
    esperado = gold[(gold["zona"] == "interior") & (gold["classe_origem"] == 3)
                    & (gold["classe_destino"] == 15)]["area_ha"].iloc[0]
    assert origem_destino.loc["Formação Florestal", "Pastagem"] == f"{esperado:,.2f}".translate(
        str.maketrans(",.", ".,")
    )

    app.radio(key="cobertura_zona").set_value("entorno").run()
    assert not app.exception
    ranking = next(t.value for t in app.dataframe if list(t.value.columns)[:1] == ["Classe de origem"])
    assert ranking["Classe de destino"].tolist() == ["Mineração"]


def test_matriz_marca_combinacoes_nao_observadas(project, pasta):  # noqa: F811
    gold = pd.read_parquet(pasta / TRANSICOES_FILE)
    extra = gold.iloc[[0]].assign(
        classe_origem=15, classe_destino=15, nome_origem="Pastagem", nome_destino="Pastagem",
        classe_mantida=True,
    )
    pd.concat([gold, extra], ignore_index=True).to_parquet(pasta / TRANSICOES_FILE, index=False)
    matriz = next(t.value for t in _run(project).dataframe if t.value.index.name == "Origem")
    assert matriz.loc["Pastagem", "Mosaico de usos"] == "—"


def test_exportacao_dos_indicadores(project, pasta, paineis):  # noqa: F811
    painel, _ = paineis
    gold = pd.read_parquet(pasta / INDICADORES_FILE)
    csv = painel.tabela_exportacao(gold, "Coleção X")
    assert csv["Zona"].tolist() == ["Interior da TI", "Entorno"]
    assert csv["Coleção"].eq("Coleção X").all()
    assert not [c for c in csv.columns if "_" in c]
    pd.testing.assert_series_equal(
        csv["Área alterada (ha)"], gold["area_alterada_ha"], check_names=False
    )
    assert "Baixar indicadores de cobertura (CSV)" in [
        b.proto.label for b in _run(project).get("download_button")
    ]


def test_mapa_sobrepoe_imagem_georreferenciada_sem_tocar_no_geotiff(project, pasta):  # noqa: F811
    antes = hashlib.sha256((pasta / MAPA_FILE).read_bytes()).hexdigest()
    app = _run(project)
    imagem, limite = _mapa(app)["layers"]
    assert imagem["image"].startswith("data:image/png;base64,")
    assert imagem["bounds"] == pytest.approx([-46.0, -3.1, -45.9, -3.0])
    assert limite["@@type"] == "PathLayer"
    cores = {cor for _, cor in _pixels(imagem).getcolors()}
    assert (217, 95, 2, 255) in cores  # floresta → pastagem
    assert (0, 0, 0, 0) in cores  # fora da área de estudo

    app.multiselect(key="cobertura_categorias").set_value([1]).run()
    visiveis = {cor for _, cor in _pixels(_mapa(app)["layers"][0]).getcolors()}
    assert visiveis == {(217, 95, 2, 255), (0, 0, 0, 0)}
    assert hashlib.sha256((pasta / MAPA_FILE).read_bytes()).hexdigest() == antes


def test_reducao_afeta_somente_a_imagem(pasta, paineis):
    _, mapa = paineis
    imagem, limites = mapa.renderizar_imagem(str(pasta / MAPA_FILE), 0, (0, 1), max_pixels=50)
    assert _pixels({"image": imagem}).size == (50, 50)
    assert limites == pytest.approx([-46.0, -3.1, -45.9, -3.0])
    with rasterio.open(pasta / MAPA_FILE) as src:
        assert src.shape == (100, 100)


def test_zona_sem_dados_nao_aparece_como_zero(project, insumos):  # noqa: F811
    _, final = _classes()
    final[40:60, 40:60] = -9999
    _gravar(insumos["raster_final"], final)
    _publicar(project, insumos, tolerancia_sem_dados_pct=100)
    app = _run(project)
    assert [v for r, v in _metricas(app) if r == "Área alterada (ha)"][0] == "Sem dado"
    assert any("sem dados" in w.value for w in app.warning)
    assert any("Zona sem pixels válidos" in i.value for i in app.info)


def test_produto_corrompido_nao_derruba_a_dashboard(project, pasta):  # noqa: F811
    (pasta / COBERTURA_FILE).write_bytes(b"corrompido")
    app = _run(project)
    assert any("cobertura da terra" in e.value for e in app.error)
    assert "Trechos mapeados" in dict(_metricas(app))


def test_produtos_de_execucoes_diferentes_geram_aviso(project, pasta):  # noqa: F811
    tabela = pd.read_parquet(pasta / INDICADORES_FILE)
    tabela["area_alterada_ha"] += 1
    tabela.to_parquet(pasta / INDICADORES_FILE, index=False)
    assert any("divergem" in w.value for w in _run(project).warning)
