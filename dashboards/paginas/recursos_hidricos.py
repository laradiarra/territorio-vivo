"""Análise nacional de drenagem e superfície de água."""

import painel_agua
import painel_hidrografia
from contexto import AGUA_GOLD_DIR, TI_PATH, hidrografia, link, visao
from design_system.components import cabecalho_pagina

cabecalho_pagina("Recursos hídricos", abrangencia="Cobertura nacional")
tema = visao("recursos_tema", "Tema", ["Drenagem", "Superfície de água"])
hidro = hidrografia()
if tema == "Drenagem":
    if hidro:
        painel_hidrografia.render_nacional(hidro[2])
else:
    agua = painel_agua.carregar_agua(AGUA_GOLD_DIR, hidro[0] if hidro else None)
    if agua:
        painel_agua.avisar_desatualizacao(agua)
        painel_agua.render_nacional(agua, TI_PATH)
link("paginas/territorios.py", "Ver uma terra indígena específica")
