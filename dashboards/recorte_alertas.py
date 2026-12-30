"""Recorte dos alertas por ano e zona.

Sem filtro, a tela usa as tabelas publicadas. Com filtro, contagens e áreas são refeitas
pelas mesmas funções da Gold sobre as interseções publicadas: alertas distintos pelo
código e área como união das geometrias, sem dupla contagem.
"""

from __future__ import annotations

import geopandas as gpd
import pandas as pd
import streamlit as st

from territorio_vivo.alertas_desmatamento import gold
from territorio_vivo.alertas_desmatamento.contrato import CRS_AREA, ZONAS


@st.cache_data(show_spinner="Lendo geometrias dos alertas...", max_entries=4)
def carregar_intersecoes(caminho: str, versao_arquivo: int) -> gpd.GeoDataFrame:
    return gpd.read_parquet(caminho).to_crs(CRS_AREA)


def mascara(dados: pd.DataFrame, anos: list[int], zonas: list[str]) -> pd.Series:
    return dados["ano_deteccao"].isin(anos) & dados["zona"].isin(zonas)


@st.cache_data(show_spinner="Recalculando o recorte...", max_entries=16)
def recalcular(caminho: str, versao_arquivo: int, anos: tuple[int, ...], zonas: tuple[str, ...],
               areas_zonas: tuple[tuple[str, float], ...]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Indicadores por zona e vetores do recorte, somente para as zonas escolhidas."""
    dados = carregar_intersecoes(caminho, versao_arquivo)
    recorte = dados[mascara(dados, list(anos), list(zonas))]
    areas = dict(areas_zonas)
    indicadores = gold.tabela_indicadores(recorte, areas)
    vetores = gold.tabela_vetores(recorte, areas)
    escolhidas = [z for z in ZONAS if z in zonas]
    return (indicadores[indicadores["zona"].isin(escolhidas)].reset_index(drop=True),
            vetores[vetores["zona"].isin(escolhidas)].reset_index(drop=True))
