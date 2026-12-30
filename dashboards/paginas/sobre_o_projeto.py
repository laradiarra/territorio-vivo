import streamlit as st

from contexto import link
from design_system.components import cabecalho_pagina, cabecalho_secao

cabecalho_pagina("Sobre o projeto", descricao="Inteligência territorial e socioambiental")
st.markdown(
    "O Território Vivo é um portfólio de engenharia de dados geoespaciais. Ele cruza dados públicos sobre "
    "terras indígenas em pipelines reproduzíveis, organizados em camadas Raw, Silver e Gold, e apresenta os "
    "resultados nesta interface."
)
cabecalho_secao("Estágio atual")
st.markdown(
    "- Cinco provas de conceito: território, drenagem, superfície de água, cobertura da terra e alertas.\n"
    "- Drenagem e água com cobertura nacional; cobertura da terra e alertas como estudos piloto.\n"
    "- Consulta exploratória local: não é um sistema de monitoramento nem um diagnóstico oficial."
)
link("paginas/fontes_e_metodologia.py", "Fontes e metodologia")
