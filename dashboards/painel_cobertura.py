"""Painel de uso e cobertura da terra (PoC 004).

Apenas apresenta a Gold: nenhuma área, variação ou percentual é recalculado aqui.
"""

from __future__ import annotations

from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from design_system import tokens
from design_system.charts import cor_zona, eixo_numerico
from design_system.components import (
    Indicador,
    cabecalho_secao,
    estado,
    ficha,
    fundamentacao,
    grupo_indicadores,
    mapa_e_leitura,
    metadados,
    nota_metodologica,
    tabela,
    titulo_componente,
)
from contexto import botao_limpar, filtro, visao
from mapa_cobertura import render_mapa
from territorio_vivo.cobertura_terra.contrato import (
    CATEGORIAS_MUDANCA, CLASSE_MANTIDA, COBERTURA_FILE, GOLD_FILES, GOLD_REPORT, INDICADORES_FILE,
    MAPA_FILE, MUDANCAS_DESTACADAS, OUTRAS_TRANSICOES, TRANSICOES_FILE, VARIACAO_FILE, ZONAS,
)
from ui_comum import (
    NOMES_ZONA, aviso_entorno, avisos_de_consistencia, baixar_csv, estilizar, formatar,
    link_documento, listar_analises, preparar, versao,
)

TOP_TRANSICOES = 10
METODO = "docs/poc-004-cobertura-terra.md"

COLUNAS_INDICADORES = [
    "codigo_ti", "nome_ti", "colecao", "ano_inicial", "ano_final", "buffer_m", "zona",
    "area_rasterizada_ha", "area_analisada_ha", "area_sem_dados_ha", "area_alterada_ha",
    "area_classe_mantida_ha", "percentual_area_alterada",
]


@st.cache_data(show_spinner="Lendo cobertura da terra...", max_entries=8)
def carregar_tabela(caminho: str, versao_arquivo: int) -> pd.DataFrame:
    return pd.read_parquet(caminho)


def carregar_analise(analise: dict) -> dict[str, pd.DataFrame]:
    tabelas = {}
    for nome in (INDICADORES_FILE, COBERTURA_FILE, VARIACAO_FILE, TRANSICOES_FILE):
        caminho = analise["pasta"] / nome
        tabelas[nome] = carregar_tabela(str(caminho), versao(caminho))
    return tabelas


def tabela_exportacao(indicadores: pd.DataFrame, colecao: str) -> pd.DataFrame:
    saida = indicadores.assign(colecao=colecao, zona=indicadores["zona"].map(NOMES_ZONA))
    return preparar(saida, COLUNAS_INDICADORES)


def _identificacao(analise: dict) -> None:
    ficha([
        ("Código da TI", analise["codigo_ti"]),
        ("Coleção MapBiomas", analise["colecao"].rsplit(" - ", 1)[-1]),
        ("Anos analisados", f"{analise['ano_inicial']} × {analise['ano_final']}"),
        ("Entorno (buffer)", formatar(analise["buffer_m"] / 1000, 1, " km")),
    ])


def _indicadores(indicadores: pd.DataFrame) -> None:
    linhas = indicadores.set_index("zona")
    with st.container(horizontal=True, gap="medium"):
        for zona in ZONAS:
            linha = linhas.loc[zona]
            with st.container(width=tokens.LARGURA_GRUPO_ZONA, border=True):
                grupo_indicadores([
                    Indicador("Área analisada (ha)", formatar(linha["area_analisada_ha"], 0)),
                    Indicador("Área alterada (ha)", formatar(linha["area_alterada_ha"], 0)),
                    Indicador("Classe alterada", formatar(linha["percentual_area_alterada"], 2, "%")),
                ], titulo=NOMES_ZONA[zona], largura=tokens.LARGURA_INDICADOR_COMPACTO)


def _leitura(analise: dict, indicadores: pd.DataFrame) -> None:
    """Ao lado do mapa: ressalvas essenciais e medidas complementares da Gold."""
    linhas = indicadores.set_index("zona")
    nota_metodologica((
        aviso_entorno(analise.get("sobreposicao_entorno")),
        "“Classe mantida” indica a mesma classe nos dois anos observados; não comprova conservação "
        "ambiental nem exclui mudanças intermediárias.",
        "As diferenças entre interior e entorno são descritivas e não demonstram causa.",
    ))
    grupo_indicadores(
        [Indicador(f"Classe mantida · {NOMES_ZONA[z]} (ha)",
                   formatar(linhas.at[z, "area_classe_mantida_ha"], 0)) for z in ZONAS],
        largura=tokens.LARGURA_GRUPO_ZONA // 2,
    )
    if linhas["area_sem_dados_ha"].gt(0).any():
        st.warning(
            "Há pixels sem dados na área de estudo, excluídos das comparações: "
            + "; ".join(
                f"{NOMES_ZONA[z]}: {formatar(linhas.at[z, 'area_sem_dados_ha'], 1, ' ha')}" for z in ZONAS
            )
            + "."
        )
    metadados(
        fonte=analise["colecao"],
        recorte=f"{analise['ano_inicial']} e {analise['ano_final']}",
        territorio=f"{analise['nome_ti']} ({analise['codigo_ti']}) e entorno",
    )


def categoria_das_transicoes(transicoes: pd.DataFrame) -> pd.Series:
    """Categoria do mapa de cada par origem → destino, pela mesma regra que gerou o GeoTIFF."""
    destacadas = {par: codigo for codigo, par in MUDANCAS_DESTACADAS.items()}
    return pd.Series(
        [CLASSE_MANTIDA if mantida else destacadas.get((o, d), OUTRAS_TRANSICOES)
         for o, d, mantida in zip(transicoes["classe_origem"], transicoes["classe_destino"],
                                  transicoes["classe_mantida"])],
        index=transicoes.index,
    )


def valores_das_categorias(transicoes: pd.DataFrame, categorias: list[int]) -> pd.DataFrame:
    """Hectares por categoria e zona; as transições são exclusivas entre si."""
    dados = transicoes.assign(categoria=categoria_das_transicoes(transicoes))
    somas = dados.groupby(["categoria", "zona"])["area_ha"].sum()
    return pd.DataFrame(
        {NOMES_ZONA[z]: [float(somas.get((c, z), 0.0)) for c in categorias] for z in ZONAS},
        index=pd.Index([CATEGORIAS_MUDANCA[c][0] for c in categorias], name="Categoria"),
    )


def _categorias_escolhidas(analise: dict, transicoes: pd.DataFrame, categorias: list[int]) -> None:
    titulo_componente("Valores das categorias escolhidas (ha)")
    if not categorias:
        st.write("Nenhuma categoria escolhida.")
        return
    tabela(valores_das_categorias(transicoes, categorias).map(lambda v: formatar(v, 2)).reset_index())
    recorte = transicoes.assign(categoria=categoria_das_transicoes(transicoes))
    recorte = recorte[recorte["categoria"].isin(categorias)].sort_values(
        ["zona", "area_ha"], ascending=[True, False])
    exportar = recorte.assign(
        zona=recorte["zona"].map(NOMES_ZONA),
        categoria=recorte["categoria"].map(lambda c: CATEGORIAS_MUDANCA[c][0]),
    )
    colunas = ["zona", "categoria", "nome_origem", "nome_destino", "area_ha"]
    with st.expander("Transições que compõem as categorias"):
        st.caption(f"{formatar(len(exportar), 0)} registros da Gold.")
        tabela(estilizar(exportar, colunas, {"area_ha": 2}))
        baixar_csv(
            f"Baixar transições escolhidas (CSV, {formatar(len(exportar), 0)} registros)",
            preparar(exportar, colunas),
            f"transicoes_ti_{analise['codigo_ti']}_{analise['ano_inicial']}_{analise['ano_final']}.csv",
            "download_cobertura_categorias",
        )


def _detalhamento(analise: dict, indicadores: pd.DataFrame, cobertura: pd.DataFrame) -> None:
    with st.expander("Tabelas e exportação"):
        titulo_componente("Indicadores por zona")
        colunas = ["zona", "area_analisada_ha", "area_alterada_ha", "area_classe_mantida_ha",
                   "percentual_area_alterada"]
        por_zona = indicadores.assign(zona=indicadores["zona"].map(NOMES_ZONA))
        tabela(estilizar(por_zona, colunas, {c: 2 for c in colunas[1:]}))
        baixar_csv(
            "Baixar indicadores de cobertura (CSV)",
            tabela_exportacao(indicadores, analise["colecao"]),
            f"indicadores_cobertura_ti_{analise['codigo_ti']}_{analise['ano_inicial']}_"
            f"{analise['ano_final']}.csv",
            "download_cobertura",
        )
        titulo_componente("Áreas por classe e ano")
        colunas = ["zona", "ano", "nome_classe", "area_ha", "percentual_zona_mapeada",
                   "status_observacao"]
        areas = cobertura.assign(zona=cobertura["zona"].map(NOMES_ZONA), ano=cobertura["ano"].astype(str))
        tabela(estilizar(areas, colunas, {"area_ha": 2, "percentual_zona_mapeada": 2}))


def _escala_classes(classes: list[dict]) -> alt.Scale:
    return alt.Scale(
        domain=[c["nome_classe"] for c in classes], range=[c["cor"] for c in classes]
    )


def _composicao(analise: dict, cobertura: pd.DataFrame) -> None:
    cabecalho_secao(f"Composição por classe em {analise['ano_inicial']} e {analise['ano_final']}")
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
                            legend=alt.Legend(title=None, orient="bottom", columns=2, labelLimit=300)),
            tooltip=[alt.Tooltip("recorte:N", title="Zona e ano"), alt.Tooltip("classe:N", title="Classe"),
                     alt.Tooltip("area:N", title="Área"), alt.Tooltip("parcela:N", title="Parcela")],
        ),
        width="stretch",
    )


def _variacoes(analise: dict, variacao: pd.DataFrame) -> None:
    cabecalho_secao(f"Variação absoluta por classe, {analise['ano_inicial']} → {analise['ano_final']}")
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
            color=cor_zona(),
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
    titulo_componente("Matriz de transição")
    st.caption(f"Linhas: {analise['ano_inicial']}; colunas: {analise['ano_final']}.")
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
    mantidas = base.transform_filter("datum.mantida").mark_rect(color=tokens.CLASSE_MANTIDA)
    mudancas = base.transform_filter("!datum.mantida").mark_rect().encode(
        color=alt.Color("area:Q", title="Área alterada (ha)",
                        scale=alt.Scale(type="sqrt", range=list(tokens.RAMPA_USO_DO_SOLO)),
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
    titulo_componente("Principais transições")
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
        alt.Chart(dados).mark_bar(color=tokens.USO_DO_SOLO, cornerRadiusEnd=4).encode(
            x=alt.X("area:Q", title="Área (ha)", axis=eixo_numerico()),
            y=alt.Y("transicao:N", sort="-x", title=None, axis=alt.Axis(labelLimit=420)),
            tooltip=[alt.Tooltip("transicao:N", title="Transição"), alt.Tooltip("valor:N", title="Área")],
        ),
        width="stretch",
    )
    colunas = ["nome_origem", "nome_destino", "area_ha"]
    tabela(estilizar(ranking, colunas, {"area_ha": 2}))


def render(gold: Path, territorios: Path) -> None:
    analises, problemas = listar_analises(gold, GOLD_REPORT, GOLD_FILES, {"colecao", "classes"})
    for problema in problemas:
        estado("indisponivel", f"Não consegui usar uma análise de cobertura da terra ({problema}). "
                               "Reexecute `python -m territorio_vivo.cobertura_terra`.")
    if not analises:
        estado("nao_processado", "Os dados de uso e cobertura da terra ainda não foram gerados. "
                                 "Execute `python -m territorio_vivo.cobertura_terra`.")
        return

    coluna, _ = st.columns([2, 1])
    escolha = coluna.selectbox("Análise disponível", list(analises),
                               key=filtro("cobertura_analise", next(iter(analises)), list(analises)))
    analise = analises[escolha]
    try:
        tabelas = carregar_analise(analise)
        indicadores = tabelas[INDICADORES_FILE]
        _identificacao(analise)
        for aviso in avisos_de_consistencia(analise["pasta"], analise, territorios):
            estado("inconsistente", aviso)
        _indicadores(indicadores)

        cabecalho_secao("Onde as classes mudaram")
        botao_limpar("cobertura_categorias", "cobertura_opacidade", "cobertura_limite",
                     chave="limpar_cobertura")
        mapa, lateral = mapa_e_leitura("cobertura")
        with mapa:
            categorias = render_mapa(analise["pasta"] / MAPA_FILE, territorios, analise["codigo_ti"])
        with lateral:
            _leitura(analise, indicadores)
        _categorias_escolhidas(analise, tabelas[TRANSICOES_FILE], categorias)

        cabecalho_secao("Exploração")
        escolhida = visao("cobertura_visao", "Visão", ["Composição", "Variação por classe", "Transições"])
        if escolhida == "Composição":
            _composicao(analise, tabelas[COBERTURA_FILE])
        elif escolhida == "Variação por classe":
            _variacoes(analise, tabelas[VARIACAO_FILE])
        else:
            zona = st.radio("Zona", list(ZONAS), format_func=NOMES_ZONA.get, horizontal=True,
                            key=filtro("cobertura_zona", ZONAS[0], list(ZONAS)))
            transicoes = tabelas[TRANSICOES_FILE]
            transicoes = transicoes[transicoes["zona"] == zona]
            if transicoes.empty:
                estado("sem_cobertura", "Zona sem pixels válidos nos dois anos.")
            else:
                _matriz(analise, transicoes)
                _ranking(transicoes)

        _detalhamento(analise, indicadores, tabelas[COBERTURA_FILE])
        with fundamentacao():
            st.markdown(
                f"Comparação pixel a pixel de {analise['ano_inicial']} e {analise['ano_final']} da "
                f"{analise['colecao']}, no interior da TI e no entorno. Áreas calculadas sobre os pixels "
                "válidos nos dois anos. Não são comparáveis aos alertas de desmatamento (outra fonte e outro "
                f"método). Método completo em {link_documento(METODO)}."
            )
    except (OSError, ValueError, KeyError) as exc:
        estado("falha", f"Não consegui ler os produtos de cobertura da terra: {exc}")
