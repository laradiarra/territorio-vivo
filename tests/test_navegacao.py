"""Navegação: páginas, isolamento, persistência de filtros e abrangência declarada."""

import shutil

import pytest

pytest.importorskip("streamlit", reason="Streamlit é opcional; necessário apenas para a dashboard")
from streamlit.testing.v1 import AppTest  # noqa: E402

from test_alertas_desmatamento import insumos as insumos_alertas  # noqa: E402, F401
from test_dashboard_hidrografia import (  # noqa: E402, F401
    APP, _ir, _metricas, _run, _selecionar, _visao, project, project_com_agua,
)

PAGINAS = sorted(p.stem for p in (APP.parent / "paginas").glob("*.py"))


def test_cada_pagina_declarada_existe_e_o_nome_e_a_url(monkeypatch):
    monkeypatch.syspath_prepend(str(APP.parent))
    from contexto import PAGINAS as declaradas

    arquivos = [arquivo for itens in declaradas.values() for arquivo, _ in itens]
    assert list(declaradas) == ["Explorar", "Analisar", "Conhecer"]
    assert sorted(a.removeprefix("paginas/").removesuffix(".py") for a in arquivos) == PAGINAS


def test_todas_as_paginas_abrem_com_dados_parciais(project):  # noqa: F811
    app = _run(project)
    for pagina in PAGINAS:
        _ir(app, pagina)
        assert app.title, pagina


def test_todas_as_paginas_abrem_sem_dado_algum(tmp_path):
    shutil.copytree(APP.parent, tmp_path / "dashboards", ignore=shutil.ignore_patterns("__pycache__"))
    app = _run(tmp_path)
    for pagina in PAGINAS:
        _ir(app, pagina)
        assert app.title, pagina
        assert not app.metric or pagina == "panorama_nacional", pagina
    _ir(app, "territorios")
    assert any("ainda não processada" in i.value for i in app.info)


def test_marca_aparece_na_navegacao(monkeypatch, project):  # noqa: F811
    import streamlit

    chamadas = []
    monkeypatch.setattr(streamlit, "logo", lambda imagem, **_: chamadas.append(imagem))
    _run(project)
    assert chamadas and chamadas[0].endswith("marca.svg")


def test_somente_a_pagina_escolhida_e_montada(project_com_agua):  # noqa: F811
    app = _run(project_com_agua)
    assert "Trechos mapeados" not in _metricas(app)
    assert len(app.get("deck_gl_json_chart")) == 1  # só o mapa nacional
    _ir(app, "sobre_o_projeto")
    assert not app.get("deck_gl_json_chart") and not app.metric and not app.dataframe


def test_panorama_resume_o_projeto_sem_generalizar_os_pilotos(project_com_agua):  # noqa: F811
    metricas = _metricas(_run(project_com_agua))
    assert metricas["Terras indígenas"] == "3"
    assert metricas["Com drenagem mapeada"] == "2"
    assert metricas["Com registro de água"] == "2"
    assert metricas["Com estudo piloto"] == "0"
    assert not [n for n in metricas if "Alerta" in n or "Classe" in n]


def test_filtros_persistem_entre_paginas(project_com_agua):  # noqa: F811
    app = _run(project_com_agua, "territorios")
    _selecionar(app, 1)
    _visao(app, "territorio_tema", "Superfície de água")
    escolhida = app.selectbox(key="filtro_ti").value
    _ir(app, "recursos_hidricos")
    _visao(app, "recursos_tema", "Superfície de água")
    app.selectbox(key="filtro_agua_ano_de").set_value(1990).run()
    _ir(app, "sobre_o_projeto")

    _ir(app, "territorios")
    assert app.selectbox(key="filtro_ti").value == escolhida
    assert app.radio(key="filtro_territorio_tema").value == "Superfície de água"
    _ir(app, "recursos_hidricos")
    assert app.radio(key="filtro_recursos_tema").value == "Superfície de água"
    assert app.selectbox(key="filtro_agua_ano_de").value == 1990


def test_periodo_do_grafico_nao_altera_os_indicadores(project_com_agua):  # noqa: F811
    app = _visao(_run(project_com_agua, "recursos_hidricos"), "recursos_tema", "Superfície de água")
    antes = _metricas(app)
    app.selectbox(key="filtro_agua_ano_ate").set_value(1995).run()
    assert not app.exception
    assert _metricas(app) == antes


def test_abrangencia_distingue_cobertura_nacional_de_piloto(project):  # noqa: F811
    app = _run(project, "recursos_hidricos")
    assert any("Cobertura nacional" in m.value for m in app.markdown)
    _ir(app, "uso_e_cobertura")
    assert any("Estudo piloto" in m.value for m in app.markdown)
    assert not any("Cobertura nacional" in m.value for m in app.markdown)
