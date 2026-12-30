"""Gráficos Altair compartilhados. O tema tipográfico vem do próprio Streamlit."""

from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

from design_system import tokens
from ui_comum import NOMES_ZONA, formatar

CORES_ZONA = {"interior": tokens.ZONA_INTERIOR, "entorno": tokens.ZONA_ENTORNO}


def eixo_numerico() -> alt.Axis:
    """Eixo numérico em pt-BR: o formato padrão do Vega escreve 12,000."""
    troca = "replace(replace(replace(format(datum.value, ',~f'), /,/g, 'X'), '.', ','), /X/g, '.')"
    return alt.Axis(labelExpr=troca)


def cor_zona(**legenda) -> alt.Color:
    return alt.Color(
        "zona:N",
        scale=alt.Scale(domain=[NOMES_ZONA[z] for z in CORES_ZONA], range=list(CORES_ZONA.values())),
        legend=alt.Legend(title=None, orient="top", **legenda),
    )


def grafico_anual(
    dados: pd.DataFrame, y: str, titulo: str, cor: str | None = None, *, tom: str = tokens.AGUA
) -> None:
    """Série por ano; o ano é categórico para não receber separador de milhar."""
    codificacao = {
        "x": alt.X(field="ano", type="ordinal", title="Ano"),
        "y": alt.Y(field=y, type="quantitative", title=titulo, axis=eixo_numerico()),
    }
    if cor:
        codificacao["color"] = alt.Color(
            field=cor, type="nominal", scale=alt.Scale(range=list(tokens.CATEGORICAS)),
            legend=alt.Legend(title=None, orient="bottom", columns=2, labelLimit=400),
        )
    dicas = dados[["ano", y] + ([cor] if cor else [])].assign(valor=dados[y].map(lambda v: formatar(v, 2)))
    codificacao["tooltip"] = [alt.Tooltip(field="ano", type="ordinal", title="Ano"),
                              alt.Tooltip(field="valor", type="nominal", title=titulo)]
    if cor:
        codificacao["tooltip"].insert(0, alt.Tooltip(field=cor, type="nominal", title="TI"))
    marca = {"strokeWidth": 2} if cor else {"strokeWidth": 2, "color": tom}
    st.altair_chart(
        alt.Chart(dicas.assign(**{y: dados[y]})).mark_line(**marca).encode(**codificacao), width="stretch"
    )


def grafico_barras(
    dados: pd.DataFrame, categoria: str, valor: str, titulo: str, *,
    ordem: str | None = "-x", casas: int = 1, tom: str = tokens.AGUA, rotular: bool = False,
) -> None:
    """Barras horizontais; `ordem=None` preserva a ordem das linhas."""
    dicas = dados[[categoria, valor]].assign(texto=dados[valor].map(lambda v: formatar(v, casas)))
    escala = alt.Undefined
    if rotular and len(dicas):
        # Folga à direita para o número não ser cortado; o eixo continua partindo do zero.
        minimo, maximo = min(float(dicas[valor].min()), 0), max(float(dicas[valor].max()), 0)
        vao = (maximo - minimo) or 1
        escala = alt.Scale(domain=[minimo - (0.18 * vao if minimo < 0 else 0), maximo + 0.18 * vao])
    base = alt.Chart(dicas).encode(
        x=alt.X(field=valor, type="quantitative", title=titulo, axis=eixo_numerico(), scale=escala),
        y=alt.Y(field=categoria, type="nominal", sort=ordem, title=None, axis=alt.Axis(labelLimit=320)),
        tooltip=[alt.Tooltip(field=categoria, type="nominal", title="Item"),
                 alt.Tooltip(field="texto", type="nominal", title=titulo)],
    )
    grafico = base.mark_bar(color=tom, cornerRadiusEnd=4)
    if rotular:
        # Um zero não tem barra: o número o distingue de um território sem registro.
        negativo = alt.datum[valor] < 0
        grafico += base.mark_text(dx=4, align="left", color=tokens.TEXT_PRIMARY).transform_filter(
            ~negativo).encode(text="texto:N")
        grafico += base.mark_text(dx=-4, align="right", color=tokens.TEXT_PRIMARY).transform_filter(
            negativo).encode(text="texto:N")
    st.altair_chart(grafico, width="stretch")
