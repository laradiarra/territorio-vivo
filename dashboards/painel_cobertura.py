"""Painel de uso e cobertura da terra (PoC 004).

Apenas apresenta a Gold: nenhuma área, variação ou percentual é recalculado aqui.
"""

from __future__ import annotations

import json
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from mapa_cobertura import render_mapa
from territorio_vivo.cobertura_terra.contrato import (
    COBERTURA_FILE, ENTORNO, GOLD_FILES, GOLD_REPORT, INDICADORES_FILE, INTERIOR,
    MAPA_FILE, TRANSICOES_FILE, VARIACAO_FILE, ZONAS,
)
from ui_comum import (
    baixar_csv, eixo_numerico, estilizar, formatar, preparar, versao,
)

NOMES_ZONA = {INTERIOR: "Interior da TI", ENTORNO: "Entorno"}
CORES_ZONA = {INTERIOR: "#2f6b4f", ENTORNO: "#c98a2b"}
# Sobreposição medida na investigação do caso estudado; não é calculada pelo pipeline.
CASO_SOBREPOSICAO = ("1501", 10_000)
TOP_TRANSICOES = 10

COLUNAS_INDICADORES = [
    "codigo_ti", "nome_ti", "colecao", "ano_inicial", "ano_final", "buffer_m", "zona",
    "area_rasterizada_ha", "area_analisada_ha", "area_sem_dados_ha", "area_alterada_ha",
    "area_classe_mantida_ha", "percentual_area_alterada",
]


@st.cache_data(show_spinner="Lendo cobertura da terra...", max_entries=8)
def carregar_tabela(caminho: str, versao_arquivo: int) -> pd.DataFrame:
    return pd.read_parquet(caminho)


def listar_analises(gold: Path) -> tuple[dict[str, dict], list[str]]:
    """Análises completas publicadas e as pastas que não puderam ser usadas."""
    analises, problemas = {}, []
    for relatorio in sorted(gold.glob(f"*/{GOLD_REPORT}")):
        pasta = relatorio.parent
        try:
            dados = json.loads(relatorio.read_text(encoding="utf-8"))
            ausentes = [n for n in GOLD_FILES if not (pasta / n).is_file()]
            if ausentes or not {"colecao", "classes"} <= dados.keys():
                raise ValueError("produtos incompletos ou de versão anterior do pipeline")
            rotulo = (
                f"{dados['nome_ti']} ({dados['codigo_ti']}) · {dados['ano_inicial']}–{dados['ano_final']}"
                f" · entorno de {formatar(dados['buffer_m'] / 1000, 1)} km"
            )
            analises[rotulo] = {**dados, "pasta": pasta}
        except (OSError, ValueError, KeyError, TypeError) as exc:
            problemas.append(f"{pasta.name}: {exc}")
    return analises, problemas


def carregar_analise(analise: dict) -> dict[str, pd.DataFrame]:
    tabelas = {}
    for nome in (INDICADORES_FILE, COBERTURA_FILE, VARIACAO_FILE, TRANSICOES_FILE):
        caminho = analise["pasta"] / nome
        tabelas[nome] = carregar_tabela(str(caminho), versao(caminho))
    return tabelas


def divergente(analise: dict, indicadores: pd.DataFrame) -> bool:
    """Relatório e tabela precisam ser da mesma execução (publicação é por arquivo)."""
    por_zona = indicadores.set_index("zona")["area_alterada_ha"]
    for zona in ZONAS:
        do_relatorio = analise["indicadores"][zona]["area_alterada_ha"]
        da_tabela = por_zona.get(zona)
        if pd.isna(da_tabela) != (do_relatorio is None):
            return True
        if do_relatorio is not None and abs(do_relatorio - da_tabela) > 1e-6:
            return True
    return False


def tabela_exportacao(indicadores: pd.DataFrame, colecao: str) -> pd.DataFrame:
    saida = indicadores.assign(colecao=colecao, zona=indicadores["zona"].map(NOMES_ZONA))
    return preparar(saida, COLUNAS_INDICADORES)


def aviso_entorno(codigo: str, buffer_m: float) -> str:
    texto = (
        "O entorno é uma faixa geométrica e pode incluir outras terras indígenas; ele não representa "
        "uma área sem proteção."
    )
    if (codigo, buffer_m) == CASO_SOBREPOSICAO:
        texto += (
            " Na versão territorial analisada (base da Funai de dezembro de 2026), uma verificação "
            "pontual encontrou sobreposição aproximada de 27% do entorno com as TIs Alto Rio Guamá e "
            "Awá. É um resultado específico dessa versão, não um indicador calculado pela dashboard."
        )
    return texto


def _identificacao(analise: dict) -> None:
    st.header(f"{analise['nome_ti']} — {analise['ano_inicial']} e {analise['ano_final']}")
    # Duas colunas por linha evitam valores truncados em telas estreitas.
    c1, c2 = st.columns(2)
    c3, c4 = st.columns(2)
    c1.metric("Código da TI", analise["codigo_ti"])
    c2.metric("Coleção MapBiomas", analise["colecao"].rsplit(" - ", 1)[-1])
    c3.metric("Anos analisados", f"{analise['ano_inicial']} × {analise['ano_final']}")
    c4.metric("Entorno (buffer)", formatar(analise["buffer_m"] / 1000, 1, " km"))
    st.caption(analise["colecao"])
    st.info(aviso_entorno(analise["codigo_ti"], analise["buffer_m"]))
    st.caption(
        "“Classe mantida” indica a mesma classe nos dois anos observados; não comprova conservação "
        "ambiental nem exclui mudanças intermediárias. As diferenças entre interior e entorno são "
        "descritivas e não demonstram causa."
    )


def _indicadores(indicadores: pd.DataFrame) -> None:
    st.subheader("Interior e entorno")
    linhas = indicadores.set_index("zona")
    # Uma linha por zona: lado a lado, as áreas seriam truncadas em telas médias.
    for zona in ZONAS:
        linha = linhas.loc[zona]
        st.markdown(f"**{NOMES_ZONA[zona]}**")
        a, b, c = st.columns(3)
        a.metric("Área analisada (ha)", formatar(linha["area_analisada_ha"], 0))
        b.metric("Área alterada (ha)", formatar(linha["area_alterada_ha"], 0))
        c.metric("Classe alterada", formatar(linha["percentual_area_alterada"], 2, "%"))
    if linhas["area_sem_dados_ha"].gt(0).any():
        st.warning(
            "Há pixels sem dados na área de estudo, excluídos das comparações: "
            + "; ".join(
                f"{NOMES_ZONA[z]}: {formatar(linhas.at[z, 'area_sem_dados_ha'], 1, ' ha')}" for z in ZONAS
            )
            + "."
        )
    colunas = ["zona", "area_analisada_ha", "area_alterada_ha", "area_classe_mantida_ha",
               "percentual_area_alterada"]
    casas = {c: 2 for c in colunas[1:]}
    tabela = indicadores.assign(zona=indicadores["zona"].map(NOMES_ZONA))
    st.dataframe(estilizar(tabela, colunas, casas), hide_index=True, width="stretch")


def _escala_classes(classes: list[dict]) -> alt.Scale:
    return alt.Scale(
        domain=[c["nome_classe"] for c in classes], range=[c["cor"] for c in classes]
    )


def _composicao(analise: dict, cobertura: pd.DataFrame) -> None:
    st.subheader(f"Composição por classe em {analise['ano_inicial']} e {analise['ano_final']}")
    dados = cobertura.dropna(subset=["area_ha"])
    dados = dados[dados["area_ha"] > 0]
    dados = pd.DataFrame({
        "recorte": dados["zona"].map(NOMES_ZONA) + " · " + dados["ano"].astype(str),
        "classe": dados["nome_classe"].astype(str),
        "percentual": dados["percentual_zona_mapeada"],
        "area": dados["area_ha"].map(lambda v: formatar(v, 2, " ha")),
        "parcela": dados["percentual_zona_mapeada"].map(lambda v: formatar(v, 2, "%")),
    })
    ordem = [f"{NOMES_ZONA[z]} · {a}" for z in ZONAS
             for a in (analise["ano_inicial"], analise["ano_final"])]
    st.altair_chart(
        alt.Chart(dados).mark_bar().encode(
            x=alt.X("percentual:Q", title="Área mapeada da zona (%)",
                    scale=alt.Scale(domain=[0, 100]), axis=eixo_numerico()),
            y=alt.Y("recorte:N", sort=ordem, title=None, axis=alt.Axis(labelLimit=260)),
            color=alt.Color("classe:N", scale=_escala_classes(analise["classes"]),
                            legend=alt.Legend(title=None, orient="bottom", columns=3, labelLimit=300)),
            tooltip=[alt.Tooltip("recorte:N", title="Zona e ano"), alt.Tooltip("classe:N", title="Classe"),
                     alt.Tooltip("area:N", title="Área"), alt.Tooltip("parcela:N", title="Parcela")],
        ),
        width="stretch",
    )
    with st.expander("Consultar áreas por classe e ano"):
        colunas = ["zona", "ano", "nome_classe", "area_ha", "percentual_zona_mapeada",
                   "status_observacao"]
        tabela = cobertura.assign(zona=cobertura["zona"].map(NOMES_ZONA), ano=cobertura["ano"].astype(str))
        st.dataframe(
            estilizar(tabela, colunas, {"area_ha": 2, "percentual_zona_mapeada": 2}),
            hide_index=True, width="stretch",
        )


def _variacoes(analise: dict, variacao: pd.DataFrame) -> None:
    st.subheader(f"Variação absoluta por classe, {analise['ano_inicial']} → {analise['ano_final']}")
    mudou = variacao.loc[variacao["variacao_ha"].fillna(0).ne(0), "classe_id"].unique()
    dados = variacao[variacao["classe_id"].isin(mudou)].dropna(subset=["variacao_ha"])
    if dados.empty:
        st.write("Não há variação de área entre os anos nas classes observadas.")
        return
    dados = pd.DataFrame({
        "zona": dados["zona"].map(NOMES_ZONA),
        "classe": dados["nome_classe"].astype(str),
        "variacao": dados["variacao_ha"],
        "valor": dados["variacao_ha"].map(lambda v: formatar(v, 2, " ha")),
    })
    st.altair_chart(
        alt.Chart(dados).mark_bar().encode(
            x=alt.X("variacao:Q", title="Variação (ha)", axis=eixo_numerico()),
            y=alt.Y("classe:N", title=None, sort="-x", axis=alt.Axis(labelLimit=320)),
            yOffset=alt.YOffset("zona:N", sort=list(NOMES_ZONA.values())),
            color=alt.Color(
                "zona:N",
                scale=alt.Scale(domain=[NOMES_ZONA[z] for z in ZONAS], range=[CORES_ZONA[z] for z in ZONAS]),
                legend=alt.Legend(title=None, orient="top"),
            ),
            tooltip=[alt.Tooltip("zona:N", title="Zona"), alt.Tooltip("classe:N", title="Classe"),
                     alt.Tooltip("valor:N", title="Variação")],
        ).properties(height=alt.Step(14)),
        width="stretch",
    )
    st.caption("Valores positivos indicam ganho de área mapeada; negativos, perda. Calculados sobre os "
               "pixels válidos nos dois anos.")


def matriz(transicoes: pd.DataFrame) -> pd.DataFrame:
    """Rearranja a Gold em origem × destino; combinação não observada fica vazia."""
    tabela = transicoes.pivot(index="nome_origem", columns="nome_destino", values="area_ha")
    tabela.index.name, tabela.columns.name = "Origem", "Destino"
    return tabela


def _matriz(analise: dict, transicoes: pd.DataFrame) -> None:
    st.markdown(f"**Matriz de transição** (linhas: {analise['ano_inicial']}; "
                f"colunas: {analise['ano_final']})")
    dados = pd.DataFrame({
        "origem": transicoes["nome_origem"].astype(str),
        "destino": transicoes["nome_destino"].astype(str),
        "area": transicoes["area_ha"],
        "mantida": transicoes["classe_mantida"],
        "valor": transicoes["area_ha"].map(lambda v: formatar(v, 2, " ha")),
    })
    base = alt.Chart(dados).encode(
        x=alt.X("destino:N", title=f"Classe em {analise['ano_final']}",
                axis=alt.Axis(labelAngle=-45, labelLimit=220, labelOverlap=False)),
        y=alt.Y("origem:N", title=f"Classe em {analise['ano_inicial']}", axis=alt.Axis(labelLimit=260, labelOverlap=False)),
        tooltip=[alt.Tooltip("origem:N", title="Origem"), alt.Tooltip("destino:N", title="Destino"),
                 alt.Tooltip("valor:N", title="Área")],
    )
    # A diagonal domina a área: fica em cinza para não apagar a escala das mudanças.
    mantidas = base.transform_filter("datum.mantida").mark_rect(color="#c9ced3")
    mudancas = base.transform_filter("!datum.mantida").mark_rect().encode(
        color=alt.Color("area:Q", title="Área alterada (ha)",
                        scale=alt.Scale(type="sqrt", scheme="oranges"),
                        legend=alt.Legend(labelExpr=eixo_numerico().labelExpr))
    )
    st.altair_chart((mantidas + mudancas).properties(height=alt.Step(32)), width="stretch")
    st.caption("Cinza: classe mantida. Célula em branco: transição não observada.")
    with st.expander("Matriz em hectares"):
        # Texto, e não Styler: o Streamlit exibiria "None" nas combinações ausentes.
        st.dataframe(matriz(transicoes).map(lambda v: formatar(v, 2, ausente="—")), width="stretch")


def principais_transicoes(transicoes: pd.DataFrame, limite: int = TOP_TRANSICOES) -> pd.DataFrame:
    return transicoes[~transicoes["classe_mantida"]].nlargest(limite, "area_ha")


def _ranking(transicoes: pd.DataFrame) -> None:
    st.markdown("**Principais transições**")
    ranking = principais_transicoes(transicoes)
    if ranking.empty:
        st.write("Nenhuma mudança de classe observada.")
        return
    dados = pd.DataFrame({
        "transicao": ranking["nome_origem"].astype(str) + " → " + ranking["nome_destino"].astype(str),
        "area": ranking["area_ha"],
        "valor": ranking["area_ha"].map(lambda v: formatar(v, 2, " ha")),
    })
    st.altair_chart(
        alt.Chart(dados).mark_bar(color="#b5651d").encode(
            x=alt.X("area:Q", title="Área (ha)", axis=eixo_numerico()),
            y=alt.Y("transicao:N", sort="-x", title=None, axis=alt.Axis(labelLimit=420)),
            tooltip=[alt.Tooltip("transicao:N", title="Transição"), alt.Tooltip("valor:N", title="Área")],
        ),
        width="stretch",
    )
    colunas = ["nome_origem", "nome_destino", "area_ha"]
    st.dataframe(estilizar(ranking, colunas, {"area_ha": 2}), hide_index=True, width="stretch")


def render(gold: Path, territorios: Path) -> None:
    analises, problemas = listar_analises(gold)
    for problema in problemas:
        st.error(f"Não consegui usar uma análise de cobertura da terra ({problema}). "
                 "Reexecute `python -m territorio_vivo.cobertura_terra`.")
    if not analises:
        st.info("Os dados de uso e cobertura da terra ainda não foram gerados. "
                "Execute `python -m territorio_vivo.cobertura_terra`.")
        return

    escolha = st.selectbox("Análise disponível", list(analises), key="cobertura_analise")
    analise = analises[escolha]
    try:
        tabelas = carregar_analise(analise)
        indicadores = tabelas[INDICADORES_FILE]
        _identificacao(analise)
        if divergente(analise, indicadores):
            st.warning("O relatório e os indicadores divergem. Reexecute "
                       "`python -m territorio_vivo.cobertura_terra`.")
        _indicadores(indicadores)
        baixar_csv(
            "Baixar indicadores de cobertura (CSV)",
            tabela_exportacao(indicadores, analise["colecao"]),
            f"indicadores_cobertura_ti_{analise['codigo_ti']}_{analise['ano_inicial']}_"
            f"{analise['ano_final']}.csv",
            "download_cobertura",
        )
        _composicao(analise, tabelas[COBERTURA_FILE])
        _variacoes(analise, tabelas[VARIACAO_FILE])

        st.subheader("Transições entre classes")
        zona = st.radio("Zona", list(ZONAS), format_func=NOMES_ZONA.get, horizontal=True,
                        key="cobertura_zona")
        transicoes = tabelas[TRANSICOES_FILE]
        transicoes = transicoes[transicoes["zona"] == zona]
        if transicoes.empty:
            st.info("Zona sem pixels válidos nos dois anos.")
        else:
            _matriz(analise, transicoes)
            _ranking(transicoes)

        st.subheader("Onde as classes mudaram")
        render_mapa(analise["pasta"] / MAPA_FILE, territorios, analise["codigo_ti"])
    except (OSError, ValueError, KeyError) as exc:
        st.error(f"Não consegui ler os produtos de cobertura da terra: {exc}")
