"""Mapa das interseções dos alertas com o interior e o entorno (PoC 005)."""

from __future__ import annotations

import json
from functools import partial
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pydeck as pdk
import shapely
import streamlit as st

from territorio_vivo.alertas_desmatamento.contrato import ENTORNO, INTERIOR, VETORES, ZONAS
from design_system import tokens
from contexto import filtro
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
    geograficas = dados.to_crs(4326).geometry
    geometrias = shapely.to_geojson(geograficas.to_numpy())
    limites = geograficas.bounds.to_numpy().tolist()
    cores = cores_por_periodo([int(ano) for ano in dados["ano_deteccao"].unique()])
    linhas = []
    for item, geometria, caixa in zip(dados.itertuples(), geometrias, limites):
        linhas.append({
            "ano": int(item.ano_deteccao),
            "zona": item.zona,
            "codigo": int(item.codigo_alerta),
            "limites": caixa,
            "feicao": {
                "type": "Feature",
                "geometry": json.loads(geometria),
                "properties": {
                    "codigo": int(item.codigo_alerta),
                    "zona": NOMES_ZONA[item.zona],
                    "zona_id": item.zona,
                    "deteccao": _data(item.data_deteccao),
                    "publicacao": _data(item.data_publicacao),
                    "vetor": VETORES.get(item.vetor_pressao, item.vetor_pressao),
                    "area": formatar(item.area_intersectada_ha, 2, " ha"),
                    "cor": rgb(cores[int(item.ano_deteccao)]),
                },
            },
        })
    return pd.DataFrame(linhas, columns=["ano", "zona", "codigo", "limites", "feicao"])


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


def render_mapa(intersecoes: Path, zonas: Path, anos_visiveis: list[int], zonas_visiveis: list[str],
                selecionado: tuple[int, str] | None, chave: str, ao_clicar) -> None:
    """Desenha o recorte; `ao_clicar(chave_do_mapa)` recebe os cliques."""
    feicoes = carregar_feicoes(str(intersecoes), versao(intersecoes))
    contornos, limites = carregar_zonas(str(zonas), versao(zonas))
    anos = sorted(feicoes["ano"].unique().tolist())

    with st.container(horizontal=True, gap="medium"):
        mostrar_ti = st.toggle("Limite da TI", key=filtro("alertas_limite_ti", True))
        mostrar_entorno = st.toggle("Limite do entorno", key=filtro("alertas_limite_entorno", True))
    visiveis = feicoes[feicoes["ano"].isin(anos_visiveis) & feicoes["zona"].isin(zonas_visiveis)]
    marcada = visiveis.iloc[0:0]
    if selecionado:
        marcada = visiveis[visiveis["codigo"].eq(selecionado[0]) & visiveis["zona"].eq(selecionado[1])]

    # O contorno do anel repete o limite da TI; a TI é desenhada por cima.
    camadas = []
    limites_legenda = []
    if mostrar_entorno:
        camadas.append(camada_limite_entorno(contornos[ENTORNO], id=f"limite_{ENTORNO}"))
        limites_legenda.append((tokens.LIMITE_ENTORNO, "Limite externo do entorno"))
    if mostrar_ti:
        camadas.append(camada_limite_ti(contornos[INTERIOR], id=f"limite_{INTERIOR}"))
        limites_legenda.insert(0, (tokens.LIMITE_TI, "Limite da TI"))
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
    vista = enquadrar(limites)
    if not marcada.empty:
        camadas.append(pdk.Layer(
            "GeoJsonLayer", id="selecionado",
            data={"type": "FeatureCollection", "features": marcada["feicao"].tolist()},
            filled=False, stroked=True, get_line_color=rgb(tokens.FEICAO_SELECIONADA),
            line_width_min_pixels=tokens.ESPESSURA_SELECIONADA, pickable=False,
        ))
        vista = enquadrar(marcada.iloc[0]["limites"], zoom_max=14)
        limites_legenda.append((tokens.FEICAO_SELECIONADA, "Alerta selecionado"))
    # A chave muda com a seleção: o mapa nunca guarda uma seleção antiga.
    chave_mapa = f"mapa_alertas_{chave}_{selecionado}"
    st.pydeck_chart(CompactDeck(
        layers=camadas,
        initial_view_state=vista,
        map_style=ESTILO_BASE,
        tooltip=dica("Alerta {codigo}\n{zona}\nDetecção: {deteccao}\nPublicação: {publicacao}\n"
                     "Pressão: {vetor}\nÁrea intersectada: {area}"),
    ), width="stretch", height=tokens.ALTURA_MAPA, key=chave_mapa,
        on_select=partial(ao_clicar, chave_mapa), selection_mode="single-object")
    legenda(
        [*[(cor, f"Detecção em {ano}") for ano, cor in cores_por_periodo(anos).items()], *limites_legenda],
        linhas=tuple(texto for _, texto in limites_legenda),
    )
    st.caption(
        f"{formatar(len(visiveis), 0)} de {formatar(len(feicoes), 0)} interseções visíveis. "
        "Alertas pequenos podem exigir aproximação para serem vistos."
    )
