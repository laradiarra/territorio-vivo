"""Painel de alertas de desmatamento (PoC 005).

Apenas apresenta a Gold: nenhuma área, contagem ou percentual é recalculado aqui.
"""

from __future__ import annotations

from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from design_system.charts import cor_zona, eixo_numerico
from design_system.components import (
    Indicador, cabecalho_pagina, cabecalho_secao, estado, ficha, grupo_indicadores, metadados,
    nota_metodologica, tabela, titulo_componente,
)
from mapa_alertas import render_mapa
from territorio_vivo.alertas_desmatamento.contrato import (
    GOLD_FILES, GOLD_REPORT, INDICADORES_FILE, INTERSECOES_FILE, SERIE_FILE, VETORES,
    VETORES_FILE, ZONAS, ZONAS_FILE,
)
from ui_comum import (
    NOMES_ZONA, ROTULOS, aviso_entorno, avisos_de_consistencia, baixar_csv, estilizar, formatar,
    listar_analises, preparar, versao,
)

COMANDO = "python -m territorio_vivo.alertas_desmatamento"
FONTE = "MapBiomas Alerta"
METODO = "docs/poc-005-alertas.md"

# (coluna, casas decimais) das comparações entre as zonas.
ABSOLUTOS = [
    ("quantidade_alertas", 0), ("area_somada_ha", 2), ("area_sem_sobreposicao_ha", 2),
    ("diferenca_sobreposicao_ha", 4), ("area_media_ha", 2), ("area_mediana_ha", 2),
    ("maior_intersecao_ha", 2),
]
PROPORCIONAIS = [
    ("area_zona_ha", 0), ("percentual_area_com_alertas", 3), ("alertas_por_100_km2", 2),
    ("dias_publicacao_media", 0), ("dias_publicacao_mediana", 0), ("dias_publicacao_min", 0),
    ("dias_publicacao_max", 0),
]
COLUNAS_ALERTAS = [
    "codigo_ti", "nome_ti", "zona", "codigo_alerta", "ano_deteccao", "data_deteccao",
    "data_imagem_anterior", "data_imagem_posterior", "data_publicacao", "dias_ate_publicacao",
    "vetor_pressao", "fontes_deteccao", "municipio", "estado", "area_informada_ha",
    "area_alerta_ha", "area_intersectada_ha",
]

AVISOS = (
    "A data de detecção não é necessariamente a data em que o desmatamento ocorreu.",
    "Ausência de alerta registrado não comprova ausência de desmatamento.",
    "O vetor de pressão é a classificação da fonte, não prova independente de causa; "
    "um alerta, sozinho, não comprova ilegalidade.",
    "O intervalo até a publicação não mede apenas o tempo de processamento da equipe.",
    "Anos recentes podem estar incompletos por atraso de publicação: uma queda não "
    "indica, por si só, redução do desmatamento.",
    "Estes valores não são diretamente comparáveis aos da aba de uso e cobertura da terra "
    "(outra fonte, outro método).",
)


@st.cache_data(show_spinner="Lendo alertas...", max_entries=12)
def carregar_tabela(caminho: str, versao_arquivo: int) -> pd.DataFrame:
    return pd.read_parquet(caminho)


def _ler(analise: dict, nome: str) -> pd.DataFrame:
    caminho = analise["pasta"] / nome
    return carregar_tabela(str(caminho), versao(caminho))


def nome_vetor(codigo: str) -> str:
    return VETORES.get(codigo, codigo)


def _identificacao(analise: dict) -> None:
    cabecalho_pagina(
        f"{analise['nome_ti']} — alertas de {analise['ano_inicial']} a {analise['ano_final']}"
    )
    versao_fonte = analise.get("versao_fonte")
    ficha([
        ("Código da TI", analise["codigo_ti"]),
        ("Período de detecção", f"{analise['ano_inicial']}–{analise['ano_final']}"),
        ("Entorno (buffer)", formatar(analise["buffer_m"] / 1000, 1, " km")),
        ("Exportação da fonte",
         pd.Timestamp(versao_fonte).strftime("%d/%m/%Y") if versao_fonte else "Não identificada"),
    ])
    sobreposicao = analise.get("sobreposicao_entorno")
    entorno = aviso_entorno(sobreposicao)
    if sobreposicao and sobreposicao["territorios"]:
        entorno += (
            f" {formatar(sobreposicao['intersecoes'], 0)} interseções do entorno tocam essas "
            f"terras ({formatar(sobreposicao['area_intersecoes_ha'], 1, ' ha')} dentro delas)."
        )
    nota_metodologica((entorno, *AVISOS))
    if versao_fonte and analise["ano_final"] >= int(versao_fonte[:4]):
        st.warning("O último ano do período é o da exportação da fonte e está incompleto.")


def _principais(analise: dict, indicadores: pd.DataFrame) -> None:
    cabecalho_secao("Indicadores principais")
    grupo_indicadores([
        Indicador("Alertas distintos", formatar(analise["alertas_distintos"], 0)),
        Indicador("Interseções com as zonas", formatar(analise["intersecoes"], 0)),
        Indicador("Alertas nas duas zonas", formatar(analise["alertas_nas_duas_zonas"], 0)),
    ])
    linhas = indicadores.set_index("zona")
    for zona in ZONAS:
        linha = linhas.loc[zona]
        grupo_indicadores([
            Indicador("Alertas", formatar(linha["quantidade_alertas"], 0)),
            Indicador("Área sem sobreposição (ha)", formatar(linha["area_sem_sobreposicao_ha"], 2)),
            Indicador("Área da zona com alertas", formatar(linha["percentual_area_com_alertas"], 3, "%")),
        ], titulo=NOMES_ZONA[zona])
    metadados(
        fonte=FONTE,
        recorte=f"detecção em {analise['ano_inicial']}–{analise['ano_final']}",
        territorio=f"{analise['nome_ti']} ({analise['codigo_ti']}) e entorno",
        metodo=METODO,
    )
    st.caption("Um alerta que cruza o limite conta uma vez em cada zona, com a parte da área que cabe a ela.")


def comparacao(indicadores: pd.DataFrame, metricas: list[tuple[str, int]]) -> pd.DataFrame:
    """Indicador nas linhas, zona nas colunas, já formatado."""
    linhas = indicadores.set_index("zona")
    return pd.DataFrame(
        {
            NOMES_ZONA[z]: [formatar(linhas.at[z, c], casas) for c, casas in metricas]
            for z in ZONAS
        },
        index=pd.Index([ROTULOS[c] for c, _ in metricas], name="Indicador"),
    )


def _barras_zona(indicadores: pd.DataFrame, coluna: str, casas: int) -> None:
    dados = pd.DataFrame({
        "zona": indicadores["zona"].map(NOMES_ZONA),
        "valor": indicadores[coluna],
        "texto": indicadores[coluna].map(lambda v: formatar(v, casas)),
    })
    st.altair_chart(
        alt.Chart(dados).mark_bar(cornerRadiusEnd=4).encode(
            x=alt.X("valor:Q", title=ROTULOS[coluna], axis=eixo_numerico()),
            y=alt.Y("zona:N", title=None, sort=list(NOMES_ZONA.values())),
            color=cor_zona().legend(None),
            tooltip=[alt.Tooltip("zona:N", title="Zona"), alt.Tooltip("texto:N", title=ROTULOS[coluna])],
        ),
        width="stretch",
    )


def _comparacao(indicadores: pd.DataFrame) -> None:
    cabecalho_secao("Interior e entorno")
    titulo_componente("Comparação absoluta")
    _barras_zona(indicadores, "area_sem_sobreposicao_ha", 2)
    tabela(comparacao(indicadores, ABSOLUTOS), hide_index=False)
    titulo_componente("Comparação proporcional ao tamanho das zonas")
    a, b = st.columns(2)
    with a:
        _barras_zona(indicadores, "percentual_area_com_alertas", 3)
    with b:
        _barras_zona(indicadores, "alertas_por_100_km2", 2)
    tabela(comparacao(indicadores, PROPORCIONAIS), hide_index=False)


def _serie(serie: pd.DataFrame) -> None:
    cabecalho_secao("Série anual por ano de detecção")
    for coluna, casas in (("quantidade_alertas", 0), ("area_sem_sobreposicao_ha", 2)):
        dados = pd.DataFrame({
            "ano": serie["ano"].astype(str),
            "zona": serie["zona"].map(NOMES_ZONA),
            "valor": serie[coluna],
            "texto": serie[coluna].map(lambda v: formatar(v, casas)),
        })
        st.altair_chart(
            alt.Chart(dados).mark_bar().encode(
                x=alt.X("ano:O", title="Ano de detecção", axis=alt.Axis(labelAngle=0)),
                xOffset=alt.XOffset("zona:N", sort=list(NOMES_ZONA.values())),
                y=alt.Y("valor:Q", title=ROTULOS[coluna], axis=eixo_numerico()),
                color=cor_zona(),
                tooltip=[alt.Tooltip("ano:O", title="Ano"), alt.Tooltip("zona:N", title="Zona"),
                         alt.Tooltip("texto:N", title=ROTULOS[coluna])],
            ),
            width="stretch",
        )
    st.caption("A área é unida dentro de cada ano: a soma dos anos pode superar a área do período.")
    with st.expander("Consultar a série em tabela"):
        colunas = ["zona", "ano", "quantidade_alertas", "area_somada_ha", "area_sem_sobreposicao_ha"]
        anual = serie.assign(zona=serie["zona"].map(NOMES_ZONA), ano=serie["ano"].astype(str))
        tabela(estilizar(anual, colunas, {"area_somada_ha": 2, "area_sem_sobreposicao_ha": 2}))


def _vetores(vetores: pd.DataFrame) -> None:
    cabecalho_secao("Vetor de pressão informado pela fonte")
    if vetores.empty:
        st.write("Nenhum alerta registrado no período.")
        return
    nomeados = _com_nomes(vetores)
    dados = nomeados.assign(texto=nomeados["quantidade_alertas"].map(lambda v: formatar(v, 0)))
    st.altair_chart(
        alt.Chart(dados[["zona", "vetor_pressao", "quantidade_alertas", "texto"]]).mark_bar().encode(
            x=alt.X("quantidade_alertas:Q", title="Alertas", axis=eixo_numerico()),
            y=alt.Y("vetor_pressao:N", title=None, sort="-x", axis=alt.Axis(labelLimit=420)),
            yOffset=alt.YOffset("zona:N", sort=list(NOMES_ZONA.values())),
            color=cor_zona(),
            tooltip=[alt.Tooltip("zona:N", title="Zona"), alt.Tooltip("vetor_pressao:N", title="Vetor"),
                     alt.Tooltip("texto:N", title="Alertas")],
        ).properties(height=alt.Step(18)),
        width="stretch",
    )
    colunas = ["zona", "vetor_pressao", "quantidade_alertas", "percentual_alertas_zona",
               "area_sem_sobreposicao_ha"]
    tabela(estilizar(nomeados, colunas, {"percentual_alertas_zona": 1, "area_sem_sobreposicao_ha": 2}))


def tabela_alertas(intersecoes: pd.DataFrame) -> pd.DataFrame:
    """Detalhamento sem geometria, com rótulos, para exportação."""
    saida = _com_nomes(intersecoes)
    datas = [c for c in COLUNAS_ALERTAS if c.startswith("data_")]
    saida[datas] = saida[datas].apply(lambda s: s.dt.strftime("%Y-%m-%d"))
    return preparar(saida, COLUNAS_ALERTAS)


def _com_nomes(tabela: pd.DataFrame) -> pd.DataFrame:
    """Códigos de zona e vetor trocados pelos rótulos exibidos."""
    saida = tabela.assign(zona=tabela["zona"].map(NOMES_ZONA))
    if "vetor_pressao" in saida:
        saida["vetor_pressao"] = saida["vetor_pressao"].map(nome_vetor)
    return saida


def _exportar(analise: dict, indicadores, serie, vetores) -> None:
    cabecalho_secao("Baixar resultados")
    sufixo = f"{analise['pasta'].name}.csv"
    caminho = analise["pasta"] / INTERSECOES_FILE
    detalhe = carregar_detalhe(str(caminho), versao(caminho))
    botoes = st.container(horizontal=True)
    for rotulo, dados, nome in (
        ("Indicadores por zona", preparar(_com_nomes(indicadores), list(indicadores.columns)), "indicadores"),
        ("Série anual", preparar(_com_nomes(serie), list(serie.columns)), "serie_anual"),
        ("Vetores de pressão", preparar(_com_nomes(vetores), list(vetores.columns)), "vetores"),
        ("Alertas por zona", tabela_alertas(detalhe), "alertas"),
    ):
        with botoes:
            baixar_csv(f"{rotulo} (CSV)", dados, f"{nome}_{sufixo}", f"download_alertas_{nome}")


@st.cache_data(show_spinner=False, max_entries=4)
def carregar_detalhe(caminho: str, versao_arquivo: int) -> pd.DataFrame:
    return pd.read_parquet(caminho, columns=COLUNAS_ALERTAS)


def render(gold: Path, territorios: Path) -> None:
    analises, problemas = listar_analises(
        gold, GOLD_REPORT, GOLD_FILES, {"indicadores", "alertas_distintos"}
    )
    for problema in problemas:
        estado("indisponivel", f"Não consegui usar uma análise de alertas ({problema}). Reexecute `{COMANDO}`.")
    if not analises:
        estado("nao_processado", f"Os dados de alertas de desmatamento ainda não foram gerados. Execute `{COMANDO}`.")
        return

    escolha = st.selectbox("Análise disponível", list(analises), key="alertas_analise")
    analise = analises[escolha]
    try:
        indicadores = _ler(analise, INDICADORES_FILE)
        serie = _ler(analise, SERIE_FILE)
        vetores = _ler(analise, VETORES_FILE)
        _identificacao(analise)
        for aviso in avisos_de_consistencia(analise["pasta"], analise, territorios):
            estado("inconsistente", aviso)
        _principais(analise, indicadores)
        _comparacao(indicadores)
        _serie(serie)
        _vetores(vetores)
        cabecalho_secao("Onde estão os alertas")
        render_mapa(analise["pasta"] / INTERSECOES_FILE, analise["pasta"] / ZONAS_FILE, escolha)
        _exportar(analise, indicadores, serie, vetores)
    except (OSError, ValueError, KeyError) as exc:
        estado("falha", f"Não consegui ler os produtos de alertas: {exc}")
