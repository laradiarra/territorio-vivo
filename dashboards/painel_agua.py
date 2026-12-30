"""Painéis da superfície de água do MapBiomas (PoC 003)."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

from design_system.charts import grafico_anual, grafico_barras
from design_system.components import (
    Indicador, cabecalho_secao, estado, fundamentacao, grupo_indicadores, indicador_variacao,
    metadados, tabela, titulo_componente,
)
from contexto import botao_limpar, filtro
from design_system import tokens
from mapa_agua import render_mapa_agua
from territorio_vivo.mapbiomas_agua.contrato import (
    ANO_FINAL, ANO_INICIAL, COLECAO, COM_REGISTRO, GOLD_REPORT, INDICADORES_FILE, SEM_REGISTRO,
    SERIE_FILE,
)
from ui_comum import (
    ROTULOS, avisos_de_consistencia, baixar_csv, estilizar, formatar, link_documento, preparar, versao,
)

FONTE = f"{COLECAO} · série anual {ANO_INICIAL}–{ANO_FINAL}"
METODO = "docs/poc-003-agua.md"

NOTA_SERIE = (
    "Questão metodológica em aberto: a soma nacional muda de forma abrupta entre 1999 e 2000. A causa "
    "ainda não foi esclarecida; comparações que atravessam esses anos pedem cautela."
)

CASAS = {
    "ano": 0, "area_agua_ha": 2, "area_agua_km2": 3, "percentual_area_com_agua": 3,
    "media_1985_1989_ha": 1, "media_2021_2025_ha": 1, "variacao_ha": 1, "variacao_pct": 1,
    "area_agua_2025_km2": 2, "pct_area_com_agua_2025": 3, "densidade_km_por_km2": 3,
}


@st.cache_data(show_spinner="Lendo superfície de água...", max_entries=2)
def carregar_dados(caminho: str, versao_arquivo: int) -> pd.DataFrame:
    return pd.read_parquet(caminho)


def carregar_agua(gold: Path, hidrografia: pd.DataFrame | None) -> dict | None:
    """Carrega a Gold de água uma vez por execução; informa ausência ou falha."""
    caminhos = {"serie": gold / SERIE_FILE, "indicadores": gold / INDICADORES_FILE}
    if not all(p.is_file() for p in caminhos.values()):
        estado(
            "nao_processado",
            "Os dados de superfície de água ainda não foram gerados. "
            "Execute `python -m territorio_vivo.mapbiomas_agua`.",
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
                estado("inconsistente", f"Superfície de água: {aviso}")
    except (OSError, ValueError) as exc:
        estado("falha", f"Não consegui ler os dados de superfície de água: {exc}")
        return None
    dados["caminhos"] = caminhos
    dados["desatualizada"] = hidrografia is not None and _desatualizada(dados["indicadores"], hidrografia)
    return dados


def _desatualizada(agua: pd.DataFrame, hidrografia: pd.DataFrame) -> bool:
    """A Gold de água copia atributos da PoC 002; detecta republicação posterior."""
    colunas = ["area_calculada_ha", "extensao_km"]
    a = agua.set_index(agua["codigo_ti"].astype(str))[colunas].sort_index()
    h = hidrografia.set_index(hidrografia["codigo_ti"].astype(str))[colunas].sort_index()
    return not (a.index.equals(h.index) and np.allclose(a.to_numpy(), h.to_numpy()))


def avisar_desatualizacao(dados: dict) -> None:
    if dados["desatualizada"]:
        estado(
            "inconsistente",
            "A superfície de água foi gerada com outra versão dos dados territoriais ou de drenagem. "
            "Reexecute `python -m territorio_vivo.mapbiomas_agua --etapa gold`.",
        )


def _eixo_anos(tabela: pd.DataFrame) -> pd.DataFrame:
    # Como número, o gráfico escreveria "1,985".
    return tabela.assign(ano=tabela["ano"].astype(str))


def _variacao_nacional(com_registro: pd.DataFrame) -> float | None:
    inicial = com_registro["media_1985_1989_ha"].sum(min_count=1)
    recente = com_registro["media_2021_2025_ha"].sum(min_count=1)
    return (recente - inicial) / inicial * 100 if inicial > 0 else None


def sintese(indicadores: pd.DataFrame) -> list[Indicador]:
    """Somas das TIs com registro; usadas no panorama e na análise de água."""
    com_registro = indicadores[indicadores["status_mapbiomas"].eq(COM_REGISTRO)]
    base = f"{formatar(len(com_registro), 0)} TIs com registro"
    variacao = indicador_variacao("Variação 1985–1989 → 2021–2025", _variacao_nacional(com_registro), 1,
                                  "%", ausente="Não calculável")
    return [
        Indicador("Superfície em 2025",
                  formatar(com_registro["area_agua_2025_km2"].sum(min_count=1), 1, " km²"), base),
        replace(variacao, contexto=f"{variacao.contexto} · {base}" if variacao.contexto else base),
    ]


def render_nacional(dados: dict, territorios: Path) -> None:
    serie, indicadores = dados["serie"], dados["indicadores"]
    cabecalho_secao("Dinâmica da superfície de água", FONTE)
    com_registro = indicadores[indicadores["status_mapbiomas"].eq(COM_REGISTRO)]
    grupo_indicadores([
        Indicador("TIs com registro", formatar(len(com_registro), 0)),
        Indicador("TIs sem registro", formatar(len(indicadores) - len(com_registro), 0)),
        *sintese(indicadores),
    ])
    st.caption(
        "Somas apenas das TIs com registro. TIs sobrepostas contam a mesma água mais de uma vez. "
        "Superfície mapeada não mede volume nem disponibilidade hídrica."
    )

    reducoes = com_registro[com_registro["variacao_ha"].lt(0)]
    aumentos = com_registro[com_registro["variacao_ha"].gt(0)]
    mapa, lateral = st.columns([3, 1])
    with mapa:
        render_mapa_agua(territorios, dados["caminhos"]["indicadores"])
    with lateral:
        grupo_indicadores([
            Indicador("TIs com redução", formatar(len(reducoes), 0)),
            Indicador("TIs com aumento", formatar(len(aumentos), 0)),
            Indicador("Sem mudança", formatar(int(com_registro["variacao_ha"].eq(0).sum()), 0)),
        ], largura=tokens.LARGURA_INDICADOR_COMPACTO)
        metadados(fonte=COLECAO, recorte="médias de 1985–1989 e 2021–2025", metodo=METODO)

    titulo_componente("Evolução anual da superfície mapeada")
    anual = serie.groupby("ano", as_index=False)["area_agua_km2"].sum(min_count=1)
    anos = [int(a) for a in anual["ano"]]
    de, ate, _ = st.columns([1, 1, 3])
    inicio = de.selectbox("Exibir de", anos, key=filtro("agua_ano_de", anos[0], anos))
    fim = ate.selectbox("até", anos, key=filtro("agua_ano_ate", anos[-1], anos))
    inicio, fim = sorted((inicio, fim))
    botao_limpar("agua_ano_de", "agua_ano_ate", chave="limpar_periodo_agua", rotulo="Série completa")
    st.caption("O período muda só o gráfico, não os indicadores.")
    if inicio <= 1999 and fim >= 2000:
        st.caption(NOTA_SERIE)
    grafico_anual(_eixo_anos(anual[anual["ano"].between(inicio, fim)]), "area_agua_km2",
                  "Superfície mapeada (km²)")

    colunas = ["nome_ti", "codigo_ti", "ufs", "media_1985_1989_ha",
               "media_2021_2025_ha", "variacao_ha", "variacao_pct"]
    with st.expander("Maiores reduções, maiores aumentos e exportação"):
        for titulo, recorte in (
            ("Maiores reduções em hectares", reducoes.nsmallest(10, "variacao_ha")),
            ("Maiores aumentos em hectares", aumentos.nlargest(10, "variacao_ha")),
        ):
            titulo_componente(titulo)
            tabela(estilizar(recorte, colunas, CASAS))
        baixar_csv(
            "Baixar indicadores de água de todas as TIs (CSV)",
            preparar(indicadores, ["nome_ti", "codigo_ti", "ufs", "status_mapbiomas", *colunas[3:],
                                   "area_agua_2025_km2", "pct_area_com_agua_2025"]),
            "indicadores_agua_todas_as_tis.csv", "download_agua_all",
        )
    with fundamentacao():
        st.markdown(
            f"Série anual da {COLECAO}, {ANO_INICIAL}–{ANO_FINAL}, por TI. A variação compara as médias de "
            "1985–1989 e 2021–2025. Proporções usam a área calculada a partir dos limites da Funai, que podem "
            f"divergir dos usados pelo MapBiomas. Método completo em {link_documento(METODO)}."
        )


def render_territorio(dados: dict, codigo: str) -> None:
    serie, indicadores = dados["serie"], dados["indicadores"]
    linhas = indicadores.loc[indicadores["codigo_ti"].astype(str).eq(codigo)]
    if linhas.empty:
        estado("sem_cobertura", "Território não encontrado nos dados de superfície de água.")
        return
    ti = linhas.iloc[0]
    if ti["status_mapbiomas"] == SEM_REGISTRO:
        estado(
            "sem_cobertura",
            "Este território não possui registro na tabela MapBiomas utilizada. "
            "Sem registro não significa superfície de água igual a zero.",
        )
        return

    historico = serie.loc[serie["codigo_ti"].astype(str).eq(codigo)].sort_values("ano")
    grupo_indicadores([
        Indicador("Superfície em 2025", formatar(ti["area_agua_2025_km2"], 2, " km²")),
        Indicador("Área da TI com água em 2025", formatar(ti["pct_area_com_agua_2025"], 3, "%")),
        indicador_variacao("Variação absoluta", ti["variacao_ha"], 1, " ha"),
        indicador_variacao("Variação percentual", ti["variacao_pct"], 1, "%", ausente="Não calculável"),
    ])
    metadados(fonte=COLECAO, recorte="médias de 1985–1989 e 2021–2025",
              territorio=f"{ti['nome_ti']} ({codigo})", metodo=METODO)
    st.caption("Variações entre as médias de 1985–1989 e 2021–2025.")
    if pd.isna(ti["variacao_pct"]):
        st.caption("A variação percentual não é calculável: a média de 1985–1989 é zero.")

    st.caption(NOTA_SERIE)
    anual, medias = st.columns([2, 1])
    with anual:
        grafico_anual(_eixo_anos(historico), "area_agua_km2", "Superfície mapeada (km²)")

    periodos = pd.DataFrame({
        "Período": ["1985–1989", "2021–2025"],
        "Área média (km²)": [ti["media_1985_1989_ha"] / 100, ti["media_2021_2025_ha"] / 100],
    })
    with medias:
        grafico_barras(periodos, "Período", "Área média (km²)", "Área média (km²)", ordem=None, casas=2)

    colunas = ["ano", "area_agua_ha", "area_agua_km2", "percentual_area_com_agua"]
    with st.expander("Dados anuais e exportação"):
        tabela(estilizar(historico.assign(ano=historico["ano"].astype(str)), colunas,
                         {k: v for k, v in CASAS.items() if k != "ano"}))
        baixar_csv("Baixar série anual desta TI (CSV)", preparar(historico, colunas),
                   f"agua_ti_{codigo}.csv", "download_agua_ti")


def render_comparacao(dados: dict, selecionadas: pd.DataFrame) -> None:
    serie, indicadores = dados["serie"], dados["indicadores"]
    st.caption(FONTE)
    codigos = selecionadas["codigo_ti"].astype(str)
    escolhidas = indicadores.loc[indicadores["codigo_ti"].astype(str).isin(codigos)]
    com_registro = escolhidas[escolhidas["status_mapbiomas"].eq(COM_REGISTRO)]
    sem_registro = escolhidas[escolhidas["status_mapbiomas"].ne(COM_REGISTRO)]
    if not sem_registro.empty:
        st.caption(
            "Sem registro MapBiomas, fora do gráfico: " + ", ".join(sem_registro["nome_ti"]) + "."
        )
    if com_registro.empty:
        estado("sem_cobertura", "Nenhuma das TIs selecionadas tem registro de superfície de água.")
        return
    colunas = ["nome_ti", "codigo_ti", "ufs", "area_agua_2025_km2", "pct_area_com_agua_2025",
               "variacao_ha", "variacao_pct"]
    if len(selecionadas) < 2:
        _tabela_comparacao(com_registro, colunas)
        return

    _grafico_comparacao(serie, com_registro)
    _tabela_comparacao(com_registro, colunas)


# rótulo -> (tipo, coluna, casas decimais). Unidades diferentes nunca dividem o mesmo eixo.
MEDIDAS_COMPARACAO = {
    "Superfície em 2025": ("barras", "area_agua_2025_km2", 2),
    "Proporção da TI em 2025": ("barras", "pct_area_com_agua_2025", 3),
    "Variação (ha)": ("barras", "variacao_ha", 1),
    "Variação (%)": ("barras", "variacao_pct", 1),
    "Série anual (km²)": ("serie", "area_agua_km2", 2),
    "Série anual (%)": ("serie", "percentual_area_com_agua", 3),
}


def _grafico_comparacao(serie: pd.DataFrame, com_registro: pd.DataFrame) -> None:
    opcoes = list(MEDIDAS_COMPARACAO)
    medida = st.radio("Indicador do gráfico", opcoes, horizontal=True,
                      key=filtro("comparacao_medida_agua", opcoes[0], opcoes))
    tipo, coluna, casas = MEDIDAS_COMPARACAO[medida]
    # Há TIs homônimas: o código impede que as séries e as barras se misturem.
    rotulado = com_registro.assign(
        rotulo=com_registro["codigo_ti"].astype(str) + " · " + com_registro["nome_ti"])

    if tipo == "serie":
        dados = serie.loc[serie["codigo_ti"].astype(str).isin(com_registro["codigo_ti"].astype(str))]
        dados = _eixo_anos(dados).assign(
            rotulo=dados["codigo_ti"].astype(str) + " · " + dados["nome_ti"])
        st.caption(NOTA_SERIE)
        grafico_anual(dados, coluna, ROTULOS[coluna], cor="rotulo")
        return

    calculaveis = rotulado.dropna(subset=[coluna])
    if not calculaveis.empty:
        grafico_barras(calculaveis, "rotulo", coluna, ROTULOS[coluna], casas=casas, rotular=True)
    sem_valor = rotulado.loc[rotulado[coluna].isna(), "rotulo"]
    if not sem_valor.empty:
        st.caption("Não calculável (média de 1985–1989 igual a zero), fora do gráfico: "
                   + ", ".join(sem_valor) + ".")
    if coluna.startswith("variacao"):
        st.caption(NOTA_SERIE)
    if coluna == "variacao_pct":
        st.caption(
            "Bases pequenas produzem percentuais muito altos. Média de 1985–1989 em hectares: "
            + "; ".join(f"{r.rotulo}: {formatar(r.media_1985_1989_ha, 1)}" for r in rotulado.itertuples())
            + "."
        )


def _tabela_comparacao(com_registro: pd.DataFrame, colunas: list[str]) -> None:
    tabela(estilizar(com_registro, colunas, CASAS))
    baixar_csv("Baixar comparação de água (CSV)", preparar(com_registro, colunas),
               "comparacao_agua_tis.csv", "download_agua_comparison")


def render_qualidade(dados: dict, relatorio_silver: Path) -> None:
    indicadores = dados["indicadores"]
    cabecalho_secao("Superfície de água: cobertura e limitações do MapBiomas")
    com = indicadores["status_mapbiomas"].eq(COM_REGISTRO)
    grupo_indicadores([
        Indicador("TIs com registro de água", formatar(int(com.sum()), 0)),
        Indicador("TIs sem registro de água", formatar(int((~com).sum()), 0)),
        Indicador("Sem variação percentual (base zero)",
                  formatar(int((com & indicadores["variacao_pct"].isna()).sum()), 0)),
    ])
    metadados(fonte=COLECAO, metodo=METODO)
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
