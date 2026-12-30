"""Mapa das interseções dos alertas com o interior e o entorno (PoC 005)."""

from __future__ import annotations

import json
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pydeck as pdk
import shapely
import streamlit as st

from territorio_vivo.alertas_desmatamento.contrato import ENTORNO, INTERIOR, VETORES, ZONAS
from design_system import tokens
from design_system.components import barra_de_filtros
from design_system.maps import (
    ESTILO_BASE, CompactDeck, camada_limite_entorno, camada_limite_ti, cores_por_periodo, dica,
    enquadrar, legenda, rgb,
)
from ui_comum import NOMES_ZONA, formatar, versao


def _data(valor) -> str:
    return "Sem dado" if pd.isna(valor) else valor.strftime("%d/%m/%Y")


@st.cache_data(show_spinner="Preparando mapa de alertas...", max_entries=4)
def carregar_feicoes(caminho: str, versao_arquivo: int) -> pd.DataFrame:
    """Uma linha por interseção: filtros e a feição GeoJSON já com o tooltip."""
    dados = gpd.read_parquet(caminho)
    geometrias = shapely.to_geojson(dados.to_crs(4326).geometry.to_numpy())
    cores = cores_por_periodo([int(ano) for ano in dados["ano_deteccao"].unique()])
    linhas = []
    for item, geometria in zip(dados.itertuples(), geometrias):
        linhas.append({
            "ano": int(item.ano_deteccao),
            "zona": item.zona,
            "feicao": {
                "type": "Feature",
                "geometry": json.loads(geometria),
                "properties": {
                    "codigo": int(item.codigo_alerta),
                    "zona": NOMES_ZONA[item.zona],
                    "deteccao": _data(item.data_deteccao),
                    "publicacao": _data(item.data_publicacao),
                    "vetor": VETORES.get(item.vetor_pressao, item.vetor_pressao),
                    "area": formatar(item.area_intersectada_ha, 2, " ha"),
                    "cor": rgb(cores[int(item.ano_deteccao)]),
                },
            },
        })
    return pd.DataFrame(linhas, columns=["ano", "zona", "feicao"])


@st.cache_data(show_spinner=False, max_entries=4)
def carregar_zonas(caminho: str, versao_arquivo: int) -> tuple[dict[str, list[dict]], list[float]]:
    """Contornos das zonas, simplificados somente para o desenho, e a extensão total."""
    zonas = gpd.read_parquet(caminho).to_crs(4326).set_index("zona")
    contornos = {}
    for zona in ZONAS:
        linhas = shapely.get_parts(shapely.boundary(zonas.geometry[zona]))
        contornos[zona] = [
            {"path": shapely.get_coordinates(linha).round(5).tolist()}
            for linha in shapely.simplify(linhas, 0.0002)
        ]
    return contornos, [float(v) for v in zonas.total_bounds]


def render_mapa(intersecoes: Path, zonas: Path, chave: str) -> None:
    feicoes = carregar_feicoes(str(intersecoes), versao(intersecoes))
    contornos, limites = carregar_zonas(str(zonas), versao(zonas))

    anos = sorted(feicoes["ano"].unique().tolist())
    a, b = barra_de_filtros(2)
    # A chave inclui a análise: os anos de uma não valem para outra.
    anos_visiveis = a.multiselect("Anos de detecção", anos, default=anos, key=f"alertas_anos_{chave}")
    zonas_visiveis = b.multiselect(
        "Zonas", list(ZONAS), default=list(ZONAS), format_func=NOMES_ZONA.get,
        key=f"alertas_zonas_{chave}",
    )
    visiveis = feicoes[feicoes["ano"].isin(anos_visiveis) & feicoes["zona"].isin(zonas_visiveis)]

    # O contorno do anel repete o limite da TI; a TI é desenhada por cima.
    camadas = [
        camada_limite_entorno(contornos[ENTORNO], id=f"limite_{ENTORNO}"),
        camada_limite_ti(contornos[INTERIOR], id=f"limite_{INTERIOR}"),
    ]
    camadas.append(pdk.Layer(
        "GeoJsonLayer",
        id="alertas",
        data={"type": "FeatureCollection", "features": visiveis["feicao"].tolist()},
        get_fill_color="properties.cor",
        get_line_color="properties.cor",
        line_width_min_pixels=2,
        pickable=True,
        auto_highlight=True,
    ))
    st.pydeck_chart(CompactDeck(
        layers=camadas,
        initial_view_state=enquadrar(limites),
        map_style=ESTILO_BASE,
        tooltip=dica("Alerta {codigo}\n{zona}\nDetecção: {deteccao}\nPublicação: {publicacao}\n"
                     "Pressão: {vetor}\nÁrea intersectada: {area}"),
    ), width="stretch", height=600)
    limites_legenda = ("Limite da TI", "Limite externo do entorno")
    legenda([
        *[(cor, f"Detecção em {ano}") for ano, cor in cores_por_periodo(anos).items()],
        (tokens.LIMITE_TI, limites_legenda[0]),
        (tokens.LIMITE_ENTORNO, limites_legenda[1]),
    ], linhas=limites_legenda)
    st.caption(
        f"{formatar(len(visiveis), 0)} de {formatar(len(feicoes), 0)} interseções visíveis. "
        "Alertas pequenos podem exigir aproximação para serem vistos."
    )
