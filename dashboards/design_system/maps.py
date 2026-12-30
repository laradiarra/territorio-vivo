"""Convenções cartográficas compartilhadas. Nada aqui altera coordenadas analíticas."""

from __future__ import annotations

import html
import json
import math

import pydeck as pdk
import streamlit as st
from pydeck.bindings.json_tools import default_serialize

from design_system import tokens

ESTILO_BASE = "light"
# Ajuste do zoom em relação ao vão da geometria: o objeto em foco cabe inteiro no mapa.
ZOOM_OFFSET = -0.5


def rgb(hexadecimal: str, alfa: int | None = None) -> list[int]:
    cor = [int(hexadecimal[i:i + 2], 16) for i in (1, 3, 5)]
    return cor if alfa is None else cor + [alfa]


class CompactDeck(pdk.Deck):
    """O PyDeck indenta o JSON; em mapas grandes, os espaços superam os próprios dados."""

    def to_json(self) -> str:
        return json.dumps(self, sort_keys=True, default=default_serialize, separators=(",", ":"))


def enquadrar(bounds, *, zoom_min: float = 3, zoom_max: float = 13) -> pdk.ViewState:
    """Enquadramento apenas visual; não altera coordenadas nem medidas analíticas."""
    west, south, east, north = map(float, bounds)
    span = max(east - west, north - south, 0.001)
    return pdk.ViewState(
        longitude=(west + east) / 2,
        latitude=(south + north) / 2,
        zoom=max(zoom_min, min(zoom_max, math.log2(360 / span) + ZOOM_OFFSET)),
        pitch=0,
        bearing=0,
    )


def camada_limite_ti(caminhos: list[dict], **opcoes) -> pdk.Layer:
    return _contorno(caminhos, tokens.LIMITE_TI, tokens.ESPESSURA_LIMITE_TI, **opcoes)


def camada_limite_entorno(caminhos: list[dict], **opcoes) -> pdk.Layer:
    return _contorno(caminhos, tokens.LIMITE_ENTORNO, tokens.ESPESSURA_LIMITE_ENTORNO, **opcoes)


def _contorno(caminhos, cor: str, espessura: float, **opcoes) -> pdk.Layer:
    return pdk.Layer(
        "PathLayer", data=caminhos, get_path="path", get_color=rgb(cor),
        get_width=espessura, width_min_pixels=espessura, pickable=False, **opcoes,
    )


def dica(texto: str) -> dict:
    """Tooltip em texto (nunca HTML: os valores vêm das fontes)."""
    return {
        "text": texto,
        "style": {
            "backgroundColor": tokens.SURFACE, "color": tokens.TEXT_PRIMARY,
            "border": f"1px solid {tokens.BORDER}", "borderRadius": f"{tokens.RAIO}px",
            "fontSize": f"{tokens.TAMANHO_METADADO}px",
        },
    }


def legenda(itens: list[tuple], linhas: tuple[str, ...] = ()) -> None:
    """Uma amostra por item (cor em hexadecimal ou lista RGB); `linhas` viram traços."""
    partes = []
    for cor, texto in itens:
        valor = cor if isinstance(cor, str) else f"rgb({cor[0]},{cor[1]},{cor[2]})"
        forma = (f'<i class="linha" style="border-color:{valor}"></i>' if texto in linhas
                 else f'<i style="background:{valor}"></i>')
        partes.append(f"<span>{forma}{html.escape(texto)}</span>")
    st.markdown(f'<div class="tv-legenda">{"".join(partes)}</div>', unsafe_allow_html=True)


def escala_divergente(negativo: str, neutro: str, positivo: str, rotulos: tuple[str, str, str]) -> None:
    esquerda, meio, direita = map(html.escape, rotulos)
    st.markdown(
        f'<div class="tv-escala"><div class="barra" style="background:linear-gradient(to right,'
        f'{negativo},{neutro},{positivo})"></div><div class="rotulos">'
        f"<span>{esquerda}</span><span>{meio}</span><span>{direita}</span></div></div>",
        unsafe_allow_html=True,
    )


def cores_por_periodo(valores: list) -> dict:
    """Cor por período em ordem crescente, sobre a rampa de um matiz.

    Até sete períodos usam degraus validados; acima disso, degraus vizinhos se repetem.
    """
    ordenados = sorted(valores)
    ultimo = len(tokens.RAMPA_PRESSAO) - 1
    passo = ultimo / max(len(ordenados) - 1, 1)
    return {v: tokens.RAMPA_PRESSAO[round(i * passo)] for i, v in enumerate(ordenados)}
