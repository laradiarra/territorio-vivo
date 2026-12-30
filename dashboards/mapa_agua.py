"""Mapa nacional da variação da superfície de água."""

from __future__ import annotations

import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pydeck as pdk
import shapely
import streamlit as st

from design_system import tokens
from design_system.components import barra_de_filtros, cabecalho_secao, estado
from design_system.maps import (
    ESTILO_BASE, CompactDeck, dica, enquadrar, escala_divergente, legenda, rgb,
)
from ui_comum import formatar, versao

REDUCAO = rgb(tokens.REDUCAO)
NEUTRO = rgb(tokens.SEM_MUDANCA)
AUMENTO = rgb(tokens.AUMENTO)
SEM_REGISTRO = rgb(tokens.SEM_INFORMACAO)
NAO_CALCULAVEL = rgb(tokens.NAO_CALCULAVEL)
PERCENTIL_ESCALA = 0.95

MEDIDAS = {
    "Variação absoluta (ha)": ("variacao_ha", " ha"),
    "Variação percentual (%)": ("variacao_pct", "%"),
}


@st.cache_data(show_spinner="Preparando limites...", max_entries=1)
def carregar_geometrias(caminho: str, versao_arquivo: int) -> gpd.GeoDataFrame:
    tis = gpd.read_parquet(caminho, columns=["codigo_ti", "geometry"])
    tis["codigo_ti"] = tis["codigo_ti"].astype(str)
    tis = tis.to_crs(4326)
    # Simplificação e arredondamento (cerca de 10 m) exclusivamente para visualização.
    simplificadas = tis.geometry.simplify(0.005, preserve_topology=True)
    tis["geometry"] = shapely.transform(simplificadas.to_numpy(), lambda c: np.round(c, 4))
    return tis


def cor_variacao(valor, limite: float) -> list[int]:
    if pd.isna(valor) or not np.isfinite(valor):
        return NAO_CALCULAVEL + [210]
    proporcao = min(abs(valor) / limite, 1)
    destino = REDUCAO if valor < 0 else AUMENTO
    return [int(a + (b - a) * proporcao) for a, b in zip(NEUTRO, destino)] + [235]


def montar_mapa(geometrias, indicadores: pd.DataFrame, coluna: str, unidade: str):
    """Retorna o GeoJSON colorido, o limite da escala e o enquadramento."""
    dados = indicadores[["codigo_ti", "nome_ti", "ufs", coluna, "status_mapbiomas"]].copy()
    dados["codigo_ti"] = dados["codigo_ti"].astype(str)
    mapa = geometrias.merge(dados, on="codigo_ti", how="left", validate="one_to_one")

    valores = mapa[coluna].dropna()
    valores = valores[np.isfinite(valores)]
    limite = (
        max(float(valores.abs().quantile(PERCENTIL_ESCALA)), 0.001)
        if not valores.empty else 1.0
    )
    sem_registro = mapa["status_mapbiomas"].ne("COM_REGISTRO")
    mapa["cor"] = [
        SEM_REGISTRO + [210] if ausente else cor_variacao(valor, limite)
        for valor, ausente in zip(mapa[coluna], sem_registro)
    ]
    mapa["variacao"] = mapa[coluna].map(
        lambda v: formatar(v, 2, unidade, ausente="Não calculável")
    )
    mapa["situacao"] = np.select(
        [sem_registro, mapa[coluna].isna(), mapa[coluna].lt(0), mapa[coluna].gt(0)],
        ["Sem registro MapBiomas", "Indicador não calculável", "Redução", "Aumento"],
        default="Sem mudança",
    )
    propriedades = ["nome_ti", "ufs", "cor", "variacao", "situacao", "geometry"]
    geojson = json.loads(mapa[propriedades].to_json(drop_id=True))
    return geojson, limite, mapa.total_bounds


@st.cache_data(show_spinner="Preparando mapa...", max_entries=2)
def _mapa_em_cache(geo_path, geo_versao, ind_path, ind_versao, coluna, unidade):
    geometrias = carregar_geometrias(geo_path, geo_versao)
    return montar_mapa(geometrias, pd.read_parquet(ind_path), coluna, unidade)


def render_mapa_agua(territorios: Path, indicadores: Path) -> None:
    cabecalho_secao("Distribuição espacial das mudanças")
    if not territorios.is_file():
        estado("indisponivel", "Camada territorial não encontrada.")
        return

    filtro, _ = barra_de_filtros([1, 1])
    escolha = filtro.radio("Representar no mapa", list(MEDIDAS), horizontal=True, key="agua_mapa_medida")
    coluna, unidade = MEDIDAS[escolha]
    geojson, limite, bounds = _mapa_em_cache(
        str(territorios), versao(territorios), str(indicadores), versao(indicadores),
        coluna, unidade,
    )
    camada = pdk.Layer(
        "GeoJsonLayer",
        geojson,
        pickable=True,
        stroked=True,
        filled=True,
        get_fill_color="properties.cor",
        get_line_color=rgb(tokens.LIMITE_TI, 140),
        line_width_min_pixels=0.5,
        auto_highlight=True,
    )
    st.pydeck_chart(CompactDeck(
        layers=[camada],
        initial_view_state=enquadrar(bounds, zoom_min=2),
        map_style=ESTILO_BASE,
        # O Streamlit já procura os campos em `properties` das feições GeoJSON.
        tooltip=dica("{nome_ti}\nUF: {ufs}\nVariação: {variacao}\nSituação: {situacao}"),
    ), width="stretch")

    escala_divergente(
        tokens.REDUCAO, tokens.SEM_MUDANCA, tokens.AUMENTO,
        (f"≤ -{formatar(limite, 1, unidade)}", "0", f"≥ +{formatar(limite, 1, unidade)}"),
    )
    legenda([(SEM_REGISTRO, "Sem registro MapBiomas"), (NAO_CALCULAVEL, "Indicador não calculável")])
    st.caption(
        "A escala de cor satura no percentil 95 dos valores absolutos; o tooltip mostra o valor integral. "
        "As cores representam mudanças agregadas por território, não a localização dos pixels de água."
    )
