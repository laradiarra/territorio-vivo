"""Dashboard local do Território Vivo: roteador das páginas.

Cada página vive em `paginas/` e só a escolhida é executada.
"""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

DASHBOARD_DIR = Path(__file__).resolve().parent
# `streamlit run` já inclui a pasta do script; outros executores (testes) não.
if str(DASHBOARD_DIR) not in sys.path:
    sys.path.insert(0, str(DASHBOARD_DIR))

from contexto import PAGINAS, preservar_filtros  # noqa: E402
from design_system.theme import configurar_pagina, marca  # noqa: E402

configurar_pagina()
marca()
preservar_filtros()

primeira = PAGINAS["Explorar"][0][0]
st.navigation({
    grupo: [st.Page(arquivo, title=titulo, default=arquivo == primeira) for arquivo, titulo in itens]
    for grupo, itens in PAGINAS.items()
}).run()
