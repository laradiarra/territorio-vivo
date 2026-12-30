"""Mapa das transformações de cobertura da terra (PoC 004).

Reduz o GeoTIFF apenas para o desenho; o arquivo analítico não é alterado.
"""

from __future__ import annotations

import base64
import io
from pathlib import Path

import geopandas as gpd
import numpy as np
import pydeck as pdk
import shapely
import streamlit as st
from PIL import Image
from rasterio.enums import Resampling

from territorio_vivo.cobertura_terra.contrato import CLASSE_MANTIDA, MUDANCA_SEM_DADOS
from territorio_vivo.cobertura_terra.raster import abrir_geotiff
from design_system import tokens
from contexto import definir, filtro
from design_system.maps import ESTILO_BASE, CompactDeck, camada_limite_ti, enquadrar, legenda
from ui_comum import versao

# Maior dimensão da imagem enviada ao navegador.
MAX_PIXELS = 1600
ZOOM_ADICIONAL = 0.5
PREFIXO_CATEGORIA = "categoria_"


@st.cache_data(show_spinner=False, max_entries=4)
def ler_categorias(caminho: str, versao_arquivo: int) -> dict[int, tuple[str, list[int]]]:
    """Rótulos e cores gravados pelo pipeline no próprio GeoTIFF."""
    with abrir_geotiff(Path(caminho)) as src:
        cores = src.colormap(1)
        return {
            int(chave.removeprefix(PREFIXO_CATEGORIA)): (
                rotulo, list(cores[int(chave.removeprefix(PREFIXO_CATEGORIA))][:3])
            )
            for chave, rotulo in sorted(src.tags().items())
            if chave.startswith(PREFIXO_CATEGORIA)
        }


@st.cache_data(show_spinner="Preparando mapa de mudanças...", max_entries=4)
def renderizar_imagem(
    caminho: str, versao_arquivo: int, visiveis: tuple[int, ...], max_pixels: int = MAX_PIXELS
) -> tuple[str, list[float]]:
    """PNG embutido (data URI) e seus limites [oeste, sul, leste, norte].

    A reamostragem por vizinho mais próximo não cria categorias intermediárias.
    """
    categorias = ler_categorias(caminho, versao_arquivo)
    with abrir_geotiff(Path(caminho)) as src:
        fator = min(1.0, max_pixels / max(src.width, src.height))
        forma = (max(1, round(src.height * fator)), max(1, round(src.width * fator)))
        dados = src.read(1, out_shape=forma, resampling=Resampling.nearest)
        limites = list(src.bounds)

    paleta = np.zeros((MUDANCA_SEM_DADOS + 1, 4), dtype=np.uint8)
    for codigo in visiveis:
        paleta[codigo] = [*categorias[codigo][1], 255]
    buffer = io.BytesIO()
    Image.fromarray(paleta[dados], mode="RGBA").save(buffer, format="PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii"), limites


@st.cache_data(show_spinner=False, max_entries=4)
def carregar_contorno(caminho: str, versao_arquivo: int, codigo: str) -> list[dict]:
    """Limite da TI, simplificado somente para o desenho."""
    ti = gpd.read_parquet(caminho, columns=["codigo_ti", "geometry"], filters=[("codigo_ti", "==", codigo)])
    linhas = shapely.get_parts(shapely.boundary(ti.to_crs(4326).geometry.to_numpy()))
    return [
        {"path": np.round(shapely.get_coordinates(linha), 5).tolist()}
        for linha in shapely.simplify(linhas, 0.0002)
    ]


def _escolher(categorias: list[int]) -> None:
    definir("cobertura_categorias", categorias)


def render_mapa(tif: Path, territorios: Path, codigo: str) -> list[int]:
    """Desenha o mapa e devolve os códigos das categorias escolhidas."""
    categorias = ler_categorias(str(tif), versao(tif))
    visiveis = st.multiselect(
        "Categorias no mapa",
        list(categorias),
        placeholder="Selecione", format_func=lambda c: categorias[c][0],
        key=filtro("cobertura_categorias", list(categorias), list(categorias), multiplo=True),
    )
    with st.container(horizontal=True):
        st.button("Todas as categorias", key="categorias_todas", on_click=_escolher,
                  args=(list(categorias),))
        st.button("Somente mudanças", key="categorias_mudancas", on_click=_escolher,
                  args=([c for c in categorias if c != CLASSE_MANTIDA],))
    c1, c2 = st.columns([2, 1], vertical_alignment="center")
    opacidade = c1.slider("Opacidade", 0.2, 1.0, step=0.05,
                          key=filtro("cobertura_opacidade", tokens.OPACIDADE_PADRAO))
    mostrar_limite = c2.toggle("Limite da TI", key=filtro("cobertura_limite", True))

    imagem, limites = renderizar_imagem(str(tif), versao(tif), tuple(sorted(visiveis)))
    camadas = [pdk.Layer(
        "BitmapLayer",
        id="mudancas",
        # Entre aspas: sem elas o PyDeck interpretaria a string como expressão.
        image=f'"{imagem}"',
        bounds=limites,
        opacity=opacidade,
    )]
    itens = [(categorias[c][1], categorias[c][0]) for c in categorias if c in visiveis]
    if mostrar_limite and territorios.is_file():
        contorno = carregar_contorno(str(territorios), versao(territorios), codigo)
        camadas.append(camada_limite_ti(contorno, id="limite_ti"))
        itens.append((tokens.LIMITE_TI, "Limite da TI"))
    vista = enquadrar(limites)
    vista.zoom += ZOOM_ADICIONAL  # o mapa é alto o bastante para aproximar o recorte
    st.pydeck_chart(CompactDeck(
        layers=camadas,
        initial_view_state=vista,
        map_style=ESTILO_BASE,
    ), width="stretch", height=tokens.ALTURA_MAPA)
    legenda(itens, linhas=("Limite da TI",))
    st.caption(
        f"Imagem reduzida para no máximo {MAX_PIXELS} pixels de lado, por vizinho mais próximo, somente "
        "para visualização: manchas pequenas podem não aparecer. Os indicadores e tabelas usam a grade "
        "original. Áreas transparentes dentro do mapa estão fora da área de estudo ou sem dados."
    )
    return sorted(visiveis)
