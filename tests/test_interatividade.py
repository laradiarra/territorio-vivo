"""Seleção por mapa e tabela, recortes filtrados, exportações e limpeza de filtros."""

import json
import re
from pathlib import Path

import pandas as pd
import pytest

pytest.importorskip("streamlit", reason="Streamlit é opcional; necessário apenas para a dashboard")
import streamlit as st  # noqa: E402

from territorio_vivo.alertas_desmatamento.contrato import (  # noqa: E402
    INDICADORES_FILE, INTERSECOES_FILE, SERIE_FILE, VETORES_FILE,
)
from test_alertas_desmatamento import insumos as insumos_alertas  # noqa: E402, F401
from test_cobertura_terra import insumos as insumos_cobertura  # noqa: E402, F401
from test_dashboard_alertas import _publicar as publicar_alertas  # noqa: E402
from test_dashboard_cobertura import _publicar as publicar_cobertura  # noqa: E402
from test_dashboard_hidrografia import (  # noqa: E402, F401
    APP, _codigos, _deck, _ficha, _graficos, _ir, _run, _visao, project, project_com_agua,
)


def _simular(monkeypatch, componente: str, prefixo: str, selecao: dict) -> None:
    """Entrega um evento de seleção, uma única vez, ao `on_select` do componente.

    O AppTest não clica em mapas nem em tabelas. O componente é interceptado para guardar o
    callback, chamado como no Streamlit: antes de a página ser montada na execução seguinte,
    lendo a seleção em `st.session_state[key]`.
    """
    original, navegacao = getattr(st, componente), st.navigation
    estado = {"pendente": None, "entregue": False}

    def falso(*args, **kwargs):
        chave = kwargs.pop("key", None)
        ao_selecionar = kwargs.pop("on_select", None)
        kwargs.pop("selection_mode", None)
        saida = original(*args, **kwargs)
        if not estado["entregue"] and ao_selecionar and str(chave).startswith(prefixo):
            estado.update(pendente=(chave, ao_selecionar), entregue=True)
            st.rerun()
        return saida

    def com_evento(*args, **kwargs):
        if estado["pendente"]:
            chave, ao_selecionar = estado["pendente"]
            estado["pendente"] = None
            st.session_state[chave] = {"selection": selecao}
            ao_selecionar()
        return navegacao(*args, **kwargs)

    monkeypatch.setattr(st, componente, falso)
    monkeypatch.setattr(st, "navigation", com_evento)


def _clique(monkeypatch, prefixo: str, camada: str, objeto: dict) -> None:
    _simular(monkeypatch, "pydeck_chart", prefixo, {"objects": {camada: [objeto]}})


def _linha(monkeypatch, prefixo: str, indice: int) -> None:
    _simular(monkeypatch, "dataframe", prefixo, {"rows": [indice], "columns": []})


def _botao(app, rotulo):
    return next(b for b in app.button if b.label == rotulo)


def _downloads(app):
    return [b.proto.label for b in app.get("download_button")]


def _metricas(app):
    return {m.label: m.value for m in app.metric}


def _multiselect(app, prefixo):
    return next(m for m in app.multiselect if str(m.key).startswith(prefixo))


def _textos(app):
    return " ".join([*(c.value for c in app.caption), *(i.value for i in app.info)])


# --- mapa nacional -----------------------------------------------------------

def test_clique_no_mapa_identifica_homonima_pelo_codigo_e_abre_territorios(monkeypatch, project):  # noqa: F811
    _clique(monkeypatch, "mapa_nacional_", "territorios",
            {"properties": {"codigo_ti": "102", "nome_ti": "Buriti"}})
    app = _run(project)
    assert ("Código da TI", "102") in _ficha(app)
    cores = {f["properties"]["codigo_ti"]: tuple(f["properties"]["cor"])
             for f in _deck(app)["layers"][0]["data"]["features"]}
    assert cores["102"] != cores["101"]  # só a escolhida é destacada, apesar do mesmo nome

    _botao(app, "Abrir em Territórios").click().run()
    assert not app.exception
    assert app.selectbox(key="filtro_ti").value == "102"
    assert ("Código da TI", "102") in _ficha(app)


def test_busca_e_alternativa_ao_mapa_e_pode_ser_limpa(project):  # noqa: F811
    app = _run(project)
    busca = app.selectbox(key="filtro_panorama_ti")
    assert busca.value is None and "101" in busca.options[0]
    nacional = _deck(app)["initialViewState"]
    busca.set_value("103").run()
    assert ("Código da TI", "103") in _ficha(app)
    assert _deck(app)["initialViewState"]["zoom"] > nacional["zoom"]
    _botao(app, "Limpar seleção").click().run()
    assert app.selectbox(key="filtro_panorama_ti").value is None
    assert _deck(app)["initialViewState"] == nacional


def test_enquadramento_cabe_no_mapa():
    import sys

    sys.path.insert(0, str(APP.parent))
    from design_system.maps import enquadrar

    for largura, altura, limites in ((620, 520, (-74, -34, -35, 5)), (300, 520, (0, 0, 10, 1))):
        vista = enquadrar(limites, zoom_min=0, tamanho=(largura, altura))
        px_por_grau = 512 * 2 ** vista.zoom / 360
        assert (limites[2] - limites[0]) * px_por_grau <= largura
        assert (limites[3] - limites[1]) * px_por_grau <= altura * 1.05


# --- trechos -----------------------------------------------------------------

def test_clique_no_trecho_mostra_atributos_e_volta_ao_territorio(monkeypatch, project):  # noqa: F811
    app = _run(project, "territorios")
    inicial = _deck(app)["initialViewState"]
    _clique(monkeypatch, "mapa_trechos_101_", "trechos", {"cotrecho": "11"})
    app.run()
    assert ("Código do trecho", "11") in _ficha(app)
    assert ("Ordem de Strahler", "2") in _ficha(app)
    assert _deck(app)["initialViewState"] != inicial
    _botao(app, "Voltar ao enquadramento da TI").click().run()
    assert _deck(app)["initialViewState"] == inicial


def test_linha_da_tabela_aproxima_o_trecho(monkeypatch, project):  # noqa: F811
    app = _run(project, "territorios")
    app.toggle(key="filtro_trechos").set_value(True).run()
    ordem = app.dataframe[-1].value["Código do trecho"].astype(str).tolist()
    _linha(monkeypatch, "tabela_trechos_101_", ordem.index("12"))
    app.run()
    assert not app.exception
    assert ("Código do trecho", "12") in _ficha(app)
    assert ("Nome na fonte", "Rio Açu") in _ficha(app)


def test_consulta_de_trechos_filtra_tabela_e_exportacao(project):  # noqa: F811
    app = _run(project, "territorios")
    app.toggle(key="filtro_trechos").set_value(True).run()
    assert "Baixar trechos da consulta (CSV, 2 registros)" in _downloads(app)
    app.selectbox(key="filtro_trechos_nome_101").set_value("Rio Açu").run()
    assert "Baixar trechos da consulta (CSV, 1 registros)" in _downloads(app)
    assert app.dataframe[-1].value["Código do trecho"].astype(str).tolist() == ["12"]
    _multiselect(app, "filtro_trechos_ordens_").set_value([2]).run()
    assert "Nenhum trecho atende" in _textos(app)
    _botao(app, "Limpar filtros").click().run()
    assert "Baixar trechos da consulta (CSV, 2 registros)" in _downloads(app)


# --- comparação --------------------------------------------------------------

def _especificacao(app):
    return json.loads(_graficos(app)[0].proto.spec)


def test_comparacao_alterna_um_indicador_por_vez(project):  # noqa: F811
    app = _run(project, "comparacao_territorial")
    app.multiselect[0].set_value(["101", "102", "103"]).run()
    medidas = app.radio(key="filtro_comparacao_medida_drenagem")
    for medida, campo in (
        ("Extensão mapeada (km)", "extensao_km"), ("Trechos", "qtd_trechos"),
        ("Densidade (km/km²)", "densidade_km_por_km2"),
        ("Extensão nomeada (%)", "percentual_extensao_nomeada"),
    ):
        medidas.set_value(medida).run()
        assert len(_graficos(app)) == 1
        assert _especificacao(app)["layer"][0]["encoding"]["x"]["field"] == campo
    # A TI sem drenagem não tem percentual: fica fora do gráfico, e não como zero.
    assert "Não se aplica" in _textos(app) and "103 · Vazia" in _textos(app)
    assert "bases pequenas" in _textos(app)


def test_comparacao_de_agua_separa_unidades_e_sinaliza_base_zero(project_com_agua):  # noqa: F811
    app = _run(project_com_agua, "comparacao_territorial")
    app.multiselect[0].set_value(["101", "102", "103"]).run()
    _visao(app, "comparacao_tema", "Superfície de água")
    assert "Sem registro MapBiomas, fora do gráfico" in _textos(app)
    app.radio(key="filtro_comparacao_medida_agua").set_value("Variação (%)").run()
    assert "Não calculável" in _textos(app) and "Média de 1985–1989" in _textos(app)
    assert "1999 e 2000" in _textos(app)
    app.radio(key="filtro_comparacao_medida_agua").set_value("Série anual (%)").run()
    assert _especificacao(app)["encoding"]["y"]["field"] == "percentual_area_com_agua"


def test_indicadores_de_agua_declaram_as_tis_com_registro(project_com_agua):  # noqa: F811
    app = _visao(_run(project_com_agua, "recursos_hidricos"), "recursos_tema", "Superfície de água")
    assert sum("2 TIs com registro" in c.value for c in app.caption) >= 2


# --- monitoramento -----------------------------------------------------------

@pytest.fixture
def alertas(project, insumos_alertas):  # noqa: F811
    return publicar_alertas(project, insumos_alertas)


def test_recorte_reproduz_a_gold_quando_nada_e_filtrado(project, alertas):  # noqa: F811
    _run(project, "monitoramento_ambiental")
    from recorte_alertas import recalcular

    caminho = alertas / INTERSECOES_FILE
    gold = pd.read_parquet(alertas / INDICADORES_FILE)
    areas = tuple(zip(gold["zona"], gold["area_zona_ha"].astype(float)))
    anos = tuple(range(2019, 2026))
    indicadores, vetores = recalcular(str(caminho), 0, anos, ("interior", "entorno"), areas)
    pd.testing.assert_frame_equal(
        indicadores, gold[indicadores.columns], check_dtype=False, rtol=1e-6)
    pd.testing.assert_frame_equal(
        vetores, pd.read_parquet(alertas / VETORES_FILE)[vetores.columns], check_dtype=False, rtol=1e-6)

    serie = pd.read_parquet(alertas / SERIE_FILE)
    um_ano, _ = recalcular(str(caminho), 0, (2021,), ("entorno",), areas)
    esperado = serie[serie["ano"].eq(2021) & serie["zona"].eq("entorno")].iloc[0]
    assert um_ano["area_sem_sobreposicao_ha"].iloc[0] == pytest.approx(
        esperado["area_sem_sobreposicao_ha"], rel=1e-6)


def test_recorte_conta_alertas_distintos_e_preserva_o_periodo_completo(project, alertas):  # noqa: F811
    app = _run(project, "monitoramento_ambiental")
    metricas = _metricas(app)
    assert metricas["Alertas distintos no recorte"] == metricas["Alertas distintos"] == "5"
    assert metricas["Interseções no recorte"] == "6"  # um alerta atravessa as duas zonas
    _multiselect(app, "filtro_alertas_zonas_").set_value(["interior"]).run()
    metricas = _metricas(app)
    assert metricas["Alertas distintos no recorte"] == "2"
    assert metricas["Alertas distintos"] == "5"
    assert "Registros do recorte (CSV, 2)" in _downloads(app)
    assert "Alertas por zona (CSV)" in _downloads(app)  # exportação completa continua
    _botao(app, "Limpar filtros").click().run()
    assert _metricas(app)["Alertas distintos no recorte"] == "5"


def test_recorte_sem_criterio_nao_vira_zero(project, alertas):  # noqa: F811
    app = _run(project, "monitoramento_ambiental")
    _multiselect(app, "filtro_alertas_anos_").set_value([]).run()
    assert not app.exception
    assert "Alertas distintos no recorte" not in _metricas(app)
    assert "Selecione ao menos um ano e uma zona" in _textos(app)
    assert not any("Registros do recorte" in r for r in _downloads(app))


def test_alerta_nas_duas_zonas_e_consultado_e_sai_com_o_filtro(monkeypatch, project, alertas):  # noqa: F811
    dados = pd.read_parquet(alertas / INTERSECOES_FILE, columns=["codigo_alerta", "zona"])
    codigo = int(dados["codigo_alerta"][dados["codigo_alerta"].duplicated()].iloc[0])
    app = _run(project, "monitoramento_ambiental")
    _clique(monkeypatch, "mapa_alertas_", "alertas",
            {"properties": {"codigo": codigo, "zona_id": "interior"}})
    app.run()
    assert ("Código do alerta", str(codigo)) in _ficha(app)
    assert "atravessa o limite" in _textos(app)
    assert any(c["id"] == "selecionado" for c in _deck(app)["layers"])

    _multiselect(app, "filtro_alertas_zonas_").set_value(["entorno"]).run()
    assert ("Código do alerta", str(codigo)) not in _ficha(app)
    assert not any(c["id"] == "selecionado" for c in _deck(app)["layers"])


def test_linha_da_tabela_seleciona_o_alerta(monkeypatch, project, alertas):  # noqa: F811
    app = _run(project, "monitoramento_ambiental")
    tabela = next(d.value for d in app.dataframe if "Código do alerta" in d.value)
    _linha(monkeypatch, "tabela_alertas_", 1)
    app.run()
    assert not app.exception
    assert ("Código do alerta", str(tabela["Código do alerta"].iloc[1])) in _ficha(app)


# --- cobertura ---------------------------------------------------------------

def test_valores_por_categoria_conservam_os_indicadores(project, insumos_cobertura):  # noqa: F811
    pasta = publicar_cobertura(project, insumos_cobertura)
    app = _run(project, "uso_e_cobertura")
    from painel_cobertura import valores_das_categorias

    transicoes = pd.read_parquet(pasta / "transicoes_cobertura.parquet")
    indicadores = pd.read_parquet(pasta / "indicadores_transformacao.parquet").set_index("zona")
    mudancas = valores_das_categorias(transicoes, [1, 2, 3, 4, 5]).sum()
    mantida = valores_das_categorias(transicoes, [0]).sum()
    for zona, nome in (("interior", "Interior da TI"), ("entorno", "Entorno")):
        assert mudancas[nome] == pytest.approx(indicadores.at[zona, "area_alterada_ha"])
        assert mantida[nome] == pytest.approx(indicadores.at[zona, "area_classe_mantida_ha"])

    _botao(app, "Somente mudanças").click().run()
    categorias = _multiselect(app, "filtro_cobertura_categorias")
    assert 0 not in categorias.value
    assert any("Baixar transições escolhidas" in r for r in _downloads(app))
    _botao(app, "Limpar filtros").click().run()
    assert 0 in _multiselect(app, "filtro_cobertura_categorias").value


# --- documentação ------------------------------------------------------------

def test_links_de_documentacao_apontam_para_arquivos_do_repositorio():
    raiz = APP.parents[1]
    codigo = "".join(p.read_text(encoding="utf-8") for p in APP.parent.rglob("*.py"))
    caminhos = set(re.findall(r'"(docs/[\w/.-]+\.md)"', codigo))
    assert caminhos
    assert not [c for c in caminhos if not (raiz / Path(c)).is_file()]
