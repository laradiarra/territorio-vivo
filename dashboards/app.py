"""Dashboard local do Território Vivo: drenagem, água, cobertura da terra e alertas.

Monta a página e o contexto de seleção; cada domínio tem o próprio painel. As
abas de cobertura e de alertas não dependem da hidrografia.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import streamlit as st

DASHBOARD_DIR = Path(__file__).resolve().parent
# `streamlit run` já inclui a pasta do script; outros executores (testes) não.
if str(DASHBOARD_DIR) not in sys.path:
    sys.path.insert(0, str(DASHBOARD_DIR))

from design_system.components import (  # noqa: E402
    cabecalho_aplicacao, cabecalho_pagina, estado, ficha, marca_lateral,
)
from design_system.theme import configurar_pagina  # noqa: E402
import painel_agua  # noqa: E402
import painel_alertas  # noqa: E402
import painel_cobertura  # noqa: E402
import painel_hidrografia  # noqa: E402
from ui_comum import avisos_de_consistencia, versao  # noqa: E402

ROOT = DASHBOARD_DIR.parent
SILVER_DIR = ROOT / "data" / "silver"
GOLD_DIR = ROOT / "data" / "gold" / "hidrografia"
AGUA_GOLD_DIR = ROOT / "data" / "gold" / "agua"
COBERTURA_GOLD_DIR = ROOT / "data" / "gold" / "cobertura_terra"
ALERTAS_GOLD_DIR = ROOT / "data" / "gold" / "alertas"
AGUA_REPORT = SILVER_DIR / "mapbiomas" / "relatorio_qualidade_superficie_agua.json"
TI_PATH = SILVER_DIR / "territorio" / "terras_indigenas.parquet"
INDICATORS_PATH = GOLD_DIR / "indicadores_hidrograficos.parquet"
DETAIL_PATH = GOLD_DIR / "hidrografia_territorial.parquet"
NAMES_PATH = GOLD_DIR / "nomenclaturas_hidrograficas.parquet"
QUALITY_PATH = SILVER_DIR / "hidrografia" / "relatorio_qualidade_hidrografia.json"
HIDRO_REPORT = GOLD_DIR / "relatorio_execucao_hidrografia.json"
MAX_COMPARACAO = 8

configurar_pagina()
marca_lateral()
cabecalho_aplicacao(
    "Consulta exploratória sobre terras indígenas: ANA BHO6, MapBiomas Água, cobertura e uso, "
    "Alerta e limites da Funai."
)


def carregar_hidrografia() -> tuple | None:
    """Indicadores, qualidade e opções do seletor; None quando não há o que exibir."""
    missing = [p for p in (INDICATORS_PATH, DETAIL_PATH, NAMES_PATH, TI_PATH, QUALITY_PATH) if not p.is_file()]
    if missing:
        # Nenhum produto da Gold: o pipeline não rodou. Só parte ausente: arquivo indisponível.
        nunca = not any(p.is_file() for p in (INDICATORS_PATH, DETAIL_PATH, NAMES_PATH))
        estado(
            "nao_processado" if nunca else "indisponivel",
            "Não encontrei todas as camadas da hidrografia (PoC 002). As abas que dependem dela ficam "
            "indisponíveis. Confira se o pipeline foi executado e se os caminhos abaixo existem.",
        )
        with st.expander("Caminhos esperados, a partir da raiz do projeto"):
            st.code("\n".join(path.relative_to(ROOT).as_posix() for path in missing), language=None)
        return None
    try:
        indicators = painel_hidrografia.load_indicators(str(INDICATORS_PATH), versao(INDICATORS_PATH))
        quality = painel_hidrografia.load_quality(QUALITY_PATH)
        relatorio = json.loads(HIDRO_REPORT.read_text(encoding="utf-8")) if HIDRO_REPORT.is_file() else {}
    except (OSError, ValueError) as exc:
        estado("falha", f"Não consegui ler os indicadores ou os relatórios da hidrografia: {exc}")
        return None
    if indicators.empty:
        estado("sem_cobertura", "A tabela de indicadores não contém registros.")
        return None
    for aviso in avisos_de_consistencia(GOLD_DIR, relatorio):
        estado("inconsistente", f"Hidrografia: {aviso}")
    options = indicators.sort_values(["nome_ti", "codigo_ti"]).copy()
    options["selecao"] = options["nome_ti"] + " — " + options["codigo_ti"] + " (" + options["ufs"] + ")"
    return indicators, quality, options


hidrografia = carregar_hidrografia()
indicators = quality = options = selected = code = agua = None
labels: list[str] = []
if hidrografia:
    indicators, quality, options = hidrografia
    labels = options["selecao"].tolist()
    selected_label = st.sidebar.selectbox("Terra indígena", labels)
    selected = options.loc[options["selecao"] == selected_label].iloc[0]
    code = str(selected["codigo_ti"])
    st.sidebar.caption("A seleção define a aba ‘Terra indígena’. As demais abas não dependem dela.")

SEM_HIDROGRAFIA = "Disponível após `python -m territorio_vivo.hidrografia`."

tab_panorama, tab_ti, tab_comparacao, tab_cobertura, tab_alertas, tab_qualidade = st.tabs(
    ["Panorama nacional", "Terra indígena", "Comparação entre TIs",
     "Uso e cobertura da terra", "Alertas de desmatamento", "Qualidade e método"]
)

with tab_panorama:
    if hidrografia:
        cabecalho_pagina("Panorama nacional")
        sub_drenagem, sub_agua = st.tabs(["Drenagem", "Superfície de água"])
        with sub_drenagem:
            painel_hidrografia.render_nacional(options)
        with sub_agua:
            agua = painel_agua.carregar_agua(AGUA_GOLD_DIR, indicators)
            if agua:
                painel_agua.avisar_desatualizacao(agua)
                painel_agua.render_nacional(agua, TI_PATH)
    else:
        st.info(SEM_HIDROGRAFIA)

with tab_ti:
    if hidrografia:
        cabecalho_pagina(f"{selected['nome_ti']} ({selected['ufs']})")
        ficha([("Código da TI", code), ("UF(s)", selected["ufs"])])
        sub_drenagem, sub_agua = st.tabs(["Drenagem", "Superfície de água"])
        with sub_drenagem:
            painel_hidrografia.render_territorio(
                selected, {"detail": DETAIL_PATH, "names": NAMES_PATH, "territory": TI_PATH}
            )
        with sub_agua:
            if agua:
                painel_agua.render_territorio(agua, code)
            else:
                estado("nao_processado", "Dados de superfície de água indisponíveis.")
    else:
        st.info(SEM_HIDROGRAFIA)

with tab_comparacao:
    if hidrografia:
        cabecalho_pagina("Comparação entre terras indígenas")
        # Valor inicial definido uma vez: trocar a TI na barra lateral não apaga a comparação.
        st.session_state.setdefault("comparacao_tis", [selected_label])
        st.session_state["comparacao_tis"] = [
            item for item in st.session_state["comparacao_tis"] if item in labels
        ]
        compare_labels = st.multiselect(
            f"Selecione até {MAX_COMPARACAO} terras indígenas",
            labels,
            max_selections=MAX_COMPARACAO,
            key="comparacao_tis",
        )
        if compare_labels:
            comparison = options.loc[options["selecao"].isin(compare_labels)]
            sub_drenagem, sub_agua = st.tabs(["Drenagem", "Superfície de água"])
            with sub_drenagem:
                painel_hidrografia.render_comparacao(comparison)
            with sub_agua:
                if agua:
                    painel_agua.render_comparacao(agua, comparison)
                else:
                    estado("nao_processado", "Dados de superfície de água indisponíveis.")
        else:
            st.info("Selecione ao menos uma terra indígena para comparar.")
    else:
        st.info(SEM_HIDROGRAFIA)

with tab_cobertura:
    painel_cobertura.render(COBERTURA_GOLD_DIR, TI_PATH)

with tab_alertas:
    painel_alertas.render(ALERTAS_GOLD_DIR, TI_PATH)

with tab_qualidade:
    if hidrografia:
        cabecalho_pagina("Qualidade e método")
        painel_hidrografia.render_qualidade(quality)
    else:
        st.info(SEM_HIDROGRAFIA)
    if agua:
        painel_agua.render_qualidade(agua, AGUA_REPORT)

st.divider()
st.caption(
    "Fontes: ANA BHO6; MapBiomas Água, Coleção 5; MapBiomas cobertura e uso da terra, Coleção 11; MapBiomas Alerta; limites "
    "territoriais da Funai. Somas entre TIs podem repetir feições em limites compartilhados ou territórios sobrepostos. Densidade de drenagem e superfície "
    "de água não medem dependência econômica nem disponibilidade hídrica."
)
