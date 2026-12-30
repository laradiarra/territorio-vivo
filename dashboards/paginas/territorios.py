"""Perfil de uma terra indígena: drenagem, água e estudos disponíveis."""

import streamlit as st

import painel_agua
import painel_hidrografia
from contexto import (
    AGUA_GOLD_DIR, DETAIL_PATH, NAMES_PATH, TI_PATH, estudos_piloto, filtro, hidrografia, link,
    por_codigo, territorios, visao,
)
from design_system.components import cabecalho_pagina, estado, ficha
from ui_comum import formatar

cabecalho_pagina("Territórios", abrangencia="Cobertura nacional")
tis = territorios()
if tis is not None:
    rotulos = por_codigo(tis)
    codigos = list(rotulos)
    coluna, _ = st.columns([2, 1])
    codigo = coluna.selectbox("Terra indígena (busque por nome ou código)", codigos,
                              format_func=rotulos.get, key=filtro("ti", codigos[0], codigos))
    ti = tis.loc[tis["codigo_ti"] == codigo].iloc[0]
    itens = [("Código da TI", codigo), ("UF(s)", ti["ufs"])]
    if "area_calculada_ha" in ti:
        itens.append(("Área calculada", formatar(ti["area_calculada_ha"], 1, " ha")))
    if "fase_administrativa" in ti:
        itens.append(("Fase administrativa", ti["fase_administrativa"]))
    ficha(itens)

    estudo = estudos_piloto().get(codigo)
    if estudo:
        with st.container(horizontal=True, vertical_alignment="center"):
            st.badge("Estudos piloto desta terra", color="orange", width="content")
            for tema, pagina in sorted(estudo["temas"].items()):
                link(pagina, tema)

    tema = visao("territorio_tema", "Tema", ["Drenagem", "Superfície de água"])
    hidro = hidrografia()
    if tema == "Drenagem":
        if hidro:
            linhas = hidro[2].loc[hidro[2]["codigo_ti"].astype(str) == codigo]
            if linhas.empty:
                estado("sem_cobertura", "Território não encontrado nos indicadores de drenagem.")
            else:
                painel_hidrografia.render_territorio(
                    linhas.iloc[0], {"detail": DETAIL_PATH, "names": NAMES_PATH, "territory": TI_PATH})
    else:
        agua = painel_agua.carregar_agua(AGUA_GOLD_DIR, hidro[0] if hidro else None)
        if agua:
            painel_agua.avisar_desatualizacao(agua)
            painel_agua.render_territorio(agua, codigo)
