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


def _mercator(latitude: float) -> float:
    """Latitude projetada, em graus equivalentes de longitude."""
    return math.degrees(math.log(math.tan(math.pi / 4 + math.radians(latitude) / 2)))


def enquadrar(bounds, *, zoom_min: float = 3, zoom_max: float = 13,
              tamanho: tuple[int, int] | None = None) -> pdk.ViewState:
    """Enquadramento apenas visual; não altera coordenadas nem medidas analíticas.

    Com `tamanho` (largura e altura aproximadas do mapa, em px), a extensão preenche
    o quadro; sem ele, o zoom sai do maior vão, com folga.
    """
    west, south, east, north = map(float, bounds)
    if tamanho:
        largura, altura = tamanho
        vao_x = max(east - west, 0.001)
        vao_y = max(_mercator(north) - _mercator(south), 0.001)
        # No nível z, os 360° ocupam 512 * 2**z px; 0,92 deixa margem.
        zoom = math.log2(0.92 * min(largura * 360 / (512 * vao_x), altura * 360 / (512 * vao_y)))
    else:
        zoom = math.log2(360 / max(east - west, north - south, 0.001)) + ZOOM_OFFSET
    return pdk.ViewState(
        longitude=(west + east) / 2,
        latitude=(south + north) / 2,
        zoom=max(zoom_min, min(zoom_max, zoom)),
        pitch=0,
        bearing=0,
    )


def feicao_selecionada(evento, camada: str) -> dict | None:
    """Atributos da feição clicada em `st.pydeck_chart(on_select=...)`; None sem seleção."""
    try:
        objeto = evento["selection"]["objects"][camada][0]
    except (KeyError, IndexError, TypeError):
        return None
    return dict(objeto.get("properties", objeto))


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
