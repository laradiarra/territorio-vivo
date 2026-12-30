"""Configuração da página e estilos dos componentes próprios."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from design_system import tokens

NOME = "Território Vivo"
SUBTITULO = "Inteligência territorial e socioambiental"
ASSETS = Path(__file__).resolve().parents[1] / "assets"


def configurar_pagina() -> None:
    """Deve ser o primeiro comando Streamlit da execução."""
    st.set_page_config(page_title=NOME, page_icon=str(ASSETS / "favicon.svg"), layout="wide")
    st.html(f"<style>{css()}</style>")


def marca() -> None:
    """Marca tipográfica provisória no topo da navegação."""
    st.logo(str(ASSETS / "marca.svg"), size="large", icon_image=str(ASSETS / "favicon.svg"))


def css() -> str:
    """Variáveis vindas dos tokens seguidas das regras de `assets/styles.css`."""
    variaveis = {
        "primary": tokens.PRIMARY, "surface": tokens.SURFACE, "border": tokens.BORDER,
        "text": tokens.TEXT_PRIMARY, "text-secondary": tokens.TEXT_SECONDARY,
        "font-title": tokens.FONTE_TITULO, "meta": f"{tokens.TAMANHO_METADADO}px",
        "radius": f"{tokens.RAIO}px",
        **{f"space-{n}": f"{v}px" for n, v in enumerate(tokens.ESPACOS, start=1)},
    }
    raiz = "".join(f"--tv-{nome}:{valor};" for nome, valor in variaveis.items())
    return f":root{{{raiz}}}\n" + (ASSETS / "styles.css").read_text(encoding="utf-8")
