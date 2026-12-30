"""Painéis da superfície de água do MapBiomas (PoC 003)."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

from mapa_agua import render_mapa_agua
from territorio_vivo.mapbiomas_agua.contrato import (
    ANO_FINAL, ANO_INICIAL, COLECAO, COM_REGISTRO, GOLD_REPORT, INDICADORES_FILE, SEM_REGISTRO,
    SERIE_FILE,
)
from ui_comum import (
    ROTULOS, avisos_de_consistencia, baixar_csv, estilizar, formatar, grafico_anual, grafico_barras, preparar, versao,
)

FONTE = f"{COLECAO} · série anual {ANO_INICIAL}–{ANO_FINAL}"

CASAS = {
    "ano": 0, "area_agua_ha": 2, "area_agua_km2": 3, "percentual_area_com_agua": 3,
    "media_1985_1989_ha": 1, "media_2021_2025_ha": 1, "variacao_ha": 1, "variacao_pct": 1,
    "area_agua_2025_km2": 2, "pct_area_com_agua_2025": 3, "densidade_km_por_km2": 3,
}


@st.cache_data(show_spinner="Lendo superfície de água...", max_entries=2)
def carregar_dados(caminho: str, versao_arquivo: int) -> pd.DataFrame:
    return pd.read_parquet(caminho)


def carregar_agua(gold: Path, hidrografia: pd.DataFrame) -> dict | None:
    """Carrega a Gold de água uma vez por execução; informa ausência ou falha."""
    caminhos = {"serie": gold / SERIE_FILE, "indicadores": gold / INDICADORES_FILE}
    if not all(p.is_file() for p in caminhos.values()):
        st.info(
            "Os dados de superfície de água ainda não foram gerados. "
            "Execute `python -m territorio_vivo.mapbiomas_agua`."
        )
        return None
    try:
        dados = {
            nome: carregar_dados(str(caminho), versao(caminho))
            for nome, caminho in caminhos.items()
        }
        relatorio = gold / GOLD_REPORT
        if relatorio.is_file():
            for aviso in avisos_de_consistencia(gold, json.loads(relatorio.read_text(encoding="utf-8"))):
                st.warning(f"Superfície de água: {aviso}")
    except (OSError, ValueError) as exc:
        st.error(f"Não consegui ler os dados de superfície de água: {exc}")
        return None
    dados["caminhos"] = caminhos
    dados["desatualizada"] = _desatualizada(dados["indicadores"], hidrografia)
    return dados


def _desatualizada(agua: pd.DataFrame, hidrografia: pd.DataFrame) -> bool:
    """A Gold de água copia atributos da PoC 002; detecta republicação posterior."""
    colunas = ["area_calculada_ha", "extensao_km"]
    a = agua.set_index(agua["codigo_ti"].astype(str))[colunas].sort_index()
    h = hidrografia.set_index(hidrografia["codigo_ti"].astype(str))[colunas].sort_index()
    return not (a.index.equals(h.index) and np.allclose(a.to_numpy(), h.to_numpy()))


def avisar_desatualizacao(dados: dict) -> None:
    if dados["desatualizada"]:
        st.warning(
            "A superfície de água foi gerada com outra versão dos dados territoriais ou de drenagem. "
            "Reexecute `python -m territorio_vivo.mapbiomas_agua --etapa gold`."
        )


def _eixo_anos(tabela: pd.DataFrame) -> pd.DataFrame:
    # Como número, o gráfico escreveria "1,985".
    return tabela.assign(ano=tabela["ano"].astype(str))


def render_nacional(dados: dict, territorios: Path) -> None:
    serie, indicadores = dados["serie"], dados["indicadores"]
    st.subheader("Dinâmica da superfície de água")
    st.caption(FONTE)
    com_registro = indicadores[indicadores["status_mapbiomas"].eq(COM_REGISTRO)]
    inicial = com_registro["media_1985_1989_ha"].sum(min_count=1)
    recente = com_registro["media_2021_2025_ha"].sum(min_count=1)
    variacao = (recente - inicial) / inicial * 100 if inicial > 0 else None

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("TIs com registro", formatar(len(com_registro), 0))
    c2.metric("TIs sem registro", formatar(len(indicadores) - len(com_registro), 0))
    c3.metric("Superfície em 2025", formatar(com_registro["area_agua_2025_km2"].sum(min_count=1), 1, " km²"))
    c4.metric("Variação 1985–1989 → 2021–2025", formatar(variacao, 1, "%", ausente="Não calculável"))
    st.caption(
        "Somas apenas das TIs com registro. TIs sobrepostas contam a mesma água mais de uma vez."
    )

    anual = serie.groupby("ano", as_index=False)["area_agua_km2"].sum(min_count=1)
    grafico_anual(_eixo_anos(anual), "area_agua_km2", "Superfície mapeada (km²)")

    render_mapa_agua(territorios, dados["caminhos"]["indicadores"])

    st.subheader("Mudanças entre 1985–1989 e 2021–2025")
    reducoes = com_registro[com_registro["variacao_ha"].lt(0)]
    aumentos = com_registro[com_registro["variacao_ha"].gt(0)]
    a, b, c = st.columns(3)
    a.metric("TIs com redução", formatar(len(reducoes), 0))
    b.metric("TIs com aumento", formatar(len(aumentos), 0))
    c.metric("Sem mudança", formatar(int(com_registro["variacao_ha"].eq(0).sum()), 0))

    colunas = ["nome_ti", "codigo_ti", "ufs", "media_1985_1989_ha",
               "media_2021_2025_ha", "variacao_ha", "variacao_pct"]
    for titulo, tabela in (
        ("Maiores reduções em hectares", reducoes.nsmallest(10, "variacao_ha")),
        ("Maiores aumentos em hectares", aumentos.nlargest(10, "variacao_ha")),
    ):
        st.markdown(f"**{titulo}**")
        st.dataframe(estilizar(tabela, colunas, CASAS), hide_index=True, width="stretch")
    baixar_csv(
        "Baixar indicadores de água de todas as TIs (CSV)",
        preparar(indicadores, ["nome_ti", "codigo_ti", "ufs", "status_mapbiomas", *colunas[3:],
                               "area_agua_2025_km2", "pct_area_com_agua_2025"]),
        "indicadores_agua_todas_as_tis.csv", "download_agua_all",
    )


def render_territorio(dados: dict, codigo: str) -> None:
    serie, indicadores = dados["serie"], dados["indicadores"]
    st.caption(FONTE)
    linhas = indicadores.loc[indicadores["codigo_ti"].astype(str).eq(codigo)]
    if linhas.empty:
        st.info("Território não encontrado nos dados de superfície de água.")
        return
    ti = linhas.iloc[0]
    if ti["status_mapbiomas"] == SEM_REGISTRO:
        st.info(
            "Este território não possui registro na tabela MapBiomas utilizada. "
            "Sem registro não significa superfície de água igual a zero."
        )
        return

    historico = serie.loc[serie["codigo_ti"].astype(str).eq(codigo)].sort_values("ano")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Superfície em 2025", formatar(ti["area_agua_2025_km2"], 2, " km²"))
    c2.metric("Área da TI com água em 2025", formatar(ti["pct_area_com_agua_2025"], 3, "%"))
    c3.metric("Variação absoluta", formatar(ti["variacao_ha"], 1, " ha"))
    c4.metric("Variação percentual", formatar(ti["variacao_pct"], 1, "%", ausente="Não calculável"))
    st.caption("Variações entre as médias de 1985–1989 e 2021–2025.")
    if pd.isna(ti["variacao_pct"]):
        st.caption("A variação percentual não é calculável: a média de 1985–1989 é zero.")

    grafico_anual(_eixo_anos(historico), "area_agua_km2", "Superfície mapeada (km²)")

    periodos = pd.DataFrame({
        "Período": ["1985–1989", "2021–2025"],
        "Área média (km²)": [ti["media_1985_1989_ha"] / 100, ti["media_2021_2025_ha"] / 100],
    })
    grafico_barras(periodos, "Período", "Área média (km²)", "Área média (km²)", ordem=None)

    colunas = ["ano", "area_agua_ha", "area_agua_km2", "percentual_area_com_agua"]
    with st.expander("Consultar dados anuais"):
        st.dataframe(
            estilizar(historico.assign(ano=historico["ano"].astype(str)), colunas,
                      {k: v for k, v in CASAS.items() if k != "ano"}),
            hide_index=True, width="stretch",
        )
    baixar_csv("Baixar série anual desta TI (CSV)", preparar(historico, colunas),
               f"agua_ti_{codigo}.csv", "download_agua_ti")


def render_comparacao(dados: dict, selecionadas: pd.DataFrame) -> None:
    serie, indicadores = dados["serie"], dados["indicadores"]
    st.caption(FONTE)
    codigos = selecionadas["codigo_ti"].astype(str)
    tabela = indicadores.loc[indicadores["codigo_ti"].astype(str).isin(codigos)]
    com_registro = tabela[tabela["status_mapbiomas"].eq(COM_REGISTRO)]
    sem_registro = tabela[tabela["status_mapbiomas"].ne(COM_REGISTRO)]
    if not sem_registro.empty:
        st.caption(
            "Sem registro MapBiomas, fora do gráfico: " + ", ".join(sem_registro["nome_ti"]) + "."
        )
    if com_registro.empty:
        st.info("Nenhuma das TIs selecionadas tem registro de superfície de água.")
        return

    opcoes = ["area_agua_km2", "percentual_area_com_agua"]
    campo = st.selectbox("Indicador", opcoes, format_func=ROTULOS.get, key="agua_medida_comparacao")
    comparacao = serie.loc[serie["codigo_ti"].astype(str).isin(com_registro["codigo_ti"].astype(str))]
    # Há TIs homônimas: o código impede que as séries se misturem.
    comparacao = _eixo_anos(comparacao).assign(
        rotulo=comparacao["codigo_ti"].astype(str) + " · " + comparacao["nome_ti"]
    )
    grafico_anual(comparacao, campo, ROTULOS[campo], cor="rotulo")

    colunas = ["nome_ti", "codigo_ti", "ufs", "area_agua_2025_km2", "pct_area_com_agua_2025",
               "variacao_ha", "variacao_pct"]
    st.dataframe(estilizar(com_registro, colunas, CASAS), hide_index=True, width="stretch")
    baixar_csv("Baixar comparação de água (CSV)", preparar(com_registro, colunas),
               "comparacao_agua_tis.csv", "download_agua_comparison")


def render_qualidade(dados: dict, relatorio_silver: Path) -> None:
    indicadores = dados["indicadores"]
    st.subheader("Superfície de água: cobertura e limitações do MapBiomas")
    com = indicadores["status_mapbiomas"].eq(COM_REGISTRO)
    q1, q2, q3 = st.columns(3)
    q1.metric("TIs com registro de água", formatar(int(com.sum()), 0))
    q2.metric("TIs sem registro de água", formatar(int((~com).sum()), 0))
    q3.metric("Sem variação percentual (base zero)",
              formatar(int((com & indicadores["variacao_pct"].isna()).sum()), 0))
    try:
        relatorio = json.loads(relatorio_silver.read_text(encoding="utf-8"))
        st.caption(
            f"{formatar(relatorio['valores_zero'], 0)} registros anuais valem zero (superfície mapeada nula), "
            "situação diferente de território sem registro."
        )
    except (OSError, ValueError, KeyError):
        st.caption("Relatório de qualidade da Silver de água indisponível.")
    st.info(
        "A superfície de água mapeada não mede volume nem disponibilidade hídrica. Proporções usam a área "
        "calculada a partir dos limites da Funai, que podem divergir dos limites usados pelo MapBiomas. "
        "Bases pequenas produzem variações percentuais muito altas: leia junto com a variação em hectares."
    )
