"""Fontes, métodos e limitações de interpretação."""

import pandas as pd
import streamlit as st

from design_system.components import cabecalho_pagina, cabecalho_secao, tabela
from painel_agua import NOTA_SERIE
from territorio_vivo.cobertura_terra.contrato import COLECAO as COLECAO_COBERTURA
from territorio_vivo.mapbiomas_agua.contrato import ANO_FINAL, ANO_INICIAL, COLECAO as COLECAO_AGUA
from ui_comum import url_documento

cabecalho_pagina("Fontes e metodologia")
FONTES = pd.DataFrame(
    [
        ("Limites de terras indígenas", "Funai", "Nacional", "docs/fontes-de-dados.md"),
        ("Drenagem", "ANA BHO6", "Nacional", "docs/poc-002-hidrografia.md"),
        ("Superfície de água", f"{COLECAO_AGUA}, {ANO_INICIAL}–{ANO_FINAL}", "Nacional",
         "docs/poc-003-agua.md"),
        ("Uso e cobertura da terra", COLECAO_COBERTURA, "Estudo piloto", "docs/poc-004-cobertura-terra.md"),
        ("Alertas de desmatamento", "MapBiomas Alerta", "Estudo piloto", "docs/poc-005-alertas.md"),
    ],
    columns=["Tema", "Fonte", "Abrangência", "Documentação"],
)
tabela(
    FONTES.assign(**{"Documentação": FONTES["Documentação"].map(url_documento)}),
    column_config={"Documentação": st.column_config.LinkColumn(display_text=r".*/blob/main/(.*)")},
)
st.caption("Os links abrem a versão publicada na branch principal do repositório.")

cabecalho_secao("Como ler os resultados")
LIMITACOES = {
    "Territórios e somas": "Somas entre TIs podem repetir feições em limites compartilhados ou em "
    "territórios sobrepostos. Há TIs homônimas: identifique-as pelo código.",
    "Drenagem": "A BHO6 é uma camada de linhas: não permite calcular área de água. Ausência de trecho ou de "
    "nome é lacuna da fonte, não ausência de rios. A densidade não mede dependência econômica nem "
    "disponibilidade hídrica.",
    "Superfície de água": "Não mede volume nem disponibilidade. “Sem registro” é diferente de zero. Bases "
    "pequenas produzem variações percentuais muito altas: leia junto com a variação em hectares.",
    "Uso e cobertura da terra": "“Classe mantida” indica a mesma classe nos dois anos observados; não "
    "comprova conservação. Diferenças entre interior e entorno não demonstram causa.",
    "Alertas de desmatamento": "A data de detecção não é a data do evento. Ausência de alerta não comprova "
    "ausência de desmatamento, e um alerta não comprova ilegalidade.",
    "Entorno": "Faixa geométrica ao redor da TI. Não representa uma área sem proteção e pode incluir outras "
    "terras indígenas.",
}
for tema, texto in LIMITACOES.items():
    with st.expander(tema):
        st.write(texto)
        if tema == "Superfície de água":
            st.write(NOTA_SERIE)
