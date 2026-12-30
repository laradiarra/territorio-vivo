"""Comparação entre até oito terras indígenas."""

import streamlit as st

import painel_agua
import painel_hidrografia
from contexto import (
    AGUA_GOLD_DIR, MAX_COMPARACAO, botao_limpar, filtro, hidrografia, por_codigo, visao,
)
from design_system.components import cabecalho_pagina

cabecalho_pagina("Comparação territorial", abrangencia="Cobertura nacional")
hidro = hidrografia()
if hidro:
    indicadores, _, opcoes = hidro
    rotulos = por_codigo(opcoes)
    codigos = list(rotulos)
    # Começa pela terra vista em Territórios; depois a seleção é independente.
    inicial = st.session_state.get("filtro_ti")
    escolhas = st.multiselect(
        f"Selecione até {MAX_COMPARACAO} terras indígenas", codigos, max_selections=MAX_COMPARACAO,
        format_func=rotulos.get, placeholder="Selecione",
        key=filtro("comparacao", [inicial if inicial in rotulos else codigos[0]], codigos, multiplo=True),
    )
    botao_limpar("comparacao", "comparacao_medida_drenagem", "comparacao_medida_agua",
                 chave="limpar_comparacao", rotulo="Limpar seleção")
    if not escolhas:
        st.info("Selecione ao menos uma terra indígena para comparar.")
    else:
        comparacao = opcoes.loc[opcoes["codigo_ti"].astype(str).isin(escolhas)]
        if len(comparacao) < 2:
            st.info("Selecione mais uma terra indígena para ver os gráficos comparativos.")
        tema = visao("comparacao_tema", "Tema", ["Drenagem", "Superfície de água"])
        if tema == "Drenagem":
            painel_hidrografia.render_comparacao(comparacao)
        else:
            agua = painel_agua.carregar_agua(AGUA_GOLD_DIR, indicadores)
            if agua:
                painel_agua.avisar_desatualizacao(agua)
                painel_agua.render_comparacao(agua, comparacao)
