"""Aba de alertas de desmatamento, sobre a Gold produzida com dados sintéticos."""

import json

import pandas as pd
import pytest

pytest.importorskip("streamlit", reason="Streamlit é opcional; necessário apenas para a dashboard")

from territorio_vivo.alertas_desmatamento.contrato import INDICADORES_FILE  # noqa: E402
from territorio_vivo.alertas_desmatamento.pipeline import run_pipeline  # noqa: E402
from test_alertas_desmatamento import ALERTAS, ANALISE, gravar_fonte, insumos  # noqa: E402, F401
from test_dashboard_hidrografia import _ficha, _ir, _notas, _run, project  # noqa: E402, F401


def _publicar(project, insumos):
    gold = project / "data/gold/alertas"
    run_pipeline(**{**insumos, "silver_dir": project / "data/silver/alertas", "gold_dir": gold})
    return gold / ANALISE


@pytest.fixture
def pasta(project, insumos):  # noqa: F811
    return _publicar(project, insumos)


def _metricas(app):
    return [(m.label, m.value) for m in app.metric]


def _mapa(app):
    for chart in app.get("deck_gl_json_chart"):
        deck = json.loads(chart.proto.json)
        if deck["layers"][-1]["id"] == "alertas":
            return deck
    raise AssertionError("mapa de alertas ausente")


def _feicoes(app):
    return _mapa(app)["layers"][-1]["data"]["features"]


def test_sem_gold_a_aba_orienta_e_o_restante_funciona(project):  # noqa: F811
    app = _run(project, "monitoramento_ambiental")
    assert any("territorio_vivo.alertas_desmatamento" in i.value for i in app.info)
    assert "Trechos mapeados" in dict(_metricas(_ir(app, "territorios")))


def test_identificacao_indicadores_e_avisos(project, pasta):  # noqa: F811
    app = _run(project, "monitoramento_ambiental")
    metricas = _metricas(app)
    ficha = _ficha(app)
    assert ("Código da TI", "101") in ficha
    assert ("Período de detecção", "2019–2025") in ficha
    assert ("Entorno (buffer)", "1,0 km") in ficha
    assert ("Exportação da fonte", "19/12/2026") in ficha
    assert ("Alertas distintos", "5") in metricas
    assert ("Interseções com as zonas", "6") in metricas
    assert [v for r, v in metricas if r == "Alertas"] == ["2", "4"]
    textos = _notas(app)
    assert "não comprova ausência de desmatamento" in textos
    assert "não comprova ilegalidade" in textos
    botoes = [b.proto.label for b in app.get("download_button")]
    assert {"Indicadores por zona (CSV)", "Série anual (CSV)", "Vetores de pressão (CSV)",
            "Alertas por zona (CSV)"} <= set(botoes)

    # Um valor alterado na Gold aparece na tela, com o aviso de divergência.
    tabela = pd.read_parquet(pasta / INDICADORES_FILE)
    tabela.loc[tabela["zona"] == "interior", "quantidade_alertas"] = 9
    tabela.to_parquet(pasta / INDICADORES_FILE, index=False)
    app.run()
    assert [v for r, v in _metricas(app) if r == "Alertas"][0] == "9"
    assert any("divergem" in w.value for w in app.warning)


def test_mapa_filtra_por_ano_e_zona_e_descreve_o_alerta(project, pasta):  # noqa: F811
    app = _run(project, "monitoramento_ambiental")
    assert len(_feicoes(app)) == 6
    propriedades = _feicoes(app)[0]["properties"]
    assert {"codigo", "deteccao", "publicacao", "vetor", "area", "zona"} <= propriedades.keys()
    assert "{codigo}" in json.dumps(_mapa(app), ensure_ascii=False) or propriedades["codigo"]

    anos = next(m for m in app.multiselect if str(m.key).startswith("filtro_alertas_anos_"))
    anos.set_value([2021]).run()
    assert sorted(f["properties"]["codigo"] for f in _feicoes(app)) == [3, 4]

    zonas = next(m for m in app.multiselect if str(m.key).startswith("filtro_alertas_zonas_"))
    zonas.set_value(["interior"]).run()
    assert _feicoes(app) == []
    assert not app.exception


def test_periodo_sem_alertas_nao_derruba_a_aba(project, insumos, tmp_path):  # noqa: F811
    insumos["fonte_path"] = gravar_fonte(tmp_path / "vazio", [ALERTAS[-1]])
    _publicar(project, insumos)
    app = _run(project, "monitoramento_ambiental")
    assert ("Alertas distintos", "0") in _metricas(app)
    assert _feicoes(app) == []
    assert not [e for e in app.error if "alertas" in e.value]


def test_produto_corrompido_nao_derruba_a_dashboard(project, pasta):  # noqa: F811
    (pasta / INDICADORES_FILE).write_bytes(b"corrompido")
    app = _run(project, "monitoramento_ambiental")
    assert any("produtos de alertas" in e.value for e in app.error)
    assert "Trechos mapeados" in dict(_metricas(_ir(app, "territorios")))


def test_sem_hidrografia_as_abas_independentes_continuam(project, pasta):  # noqa: F811
    (project / "data/gold/hidrografia/indicadores_hidrograficos.parquet").unlink()
    app = _run(project)
    assert any("PoC 002" in e.value for e in app.error)
    assert ("Alertas distintos", "5") in _metricas(_ir(app, "monitoramento_ambiental"))