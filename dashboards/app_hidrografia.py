"""Dashboard local de água, hidrografia e cobertura da terra nas Terras Indígenas.

Monta a página e o contexto de seleção; cada domínio tem o próprio painel.
"""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

DASHBOARD_DIR = Path(__file__).resolve().parent
# `streamlit run` já inclui a pasta do script; outros executores (testes) não.
if str(DASHBOARD_DIR) not in sys.path:
    sys.path.insert(0, str(DASHBOARD_DIR))

import painel_agua  # noqa: E402
import painel_cobertura  # noqa: E402
import painel_hidrografia  # noqa: E402
from ui_comum import versao  # noqa: E402

ROOT = DASHBOARD_DIR.parent
SILVER_DIR = ROOT / "data" / "silver"
GOLD_DIR = ROOT / "data" / "gold" / "hidrografia"
AGUA_GOLD_DIR = ROOT / "data" / "gold" / "agua"
COBERTURA_GOLD_DIR = ROOT / "data" / "gold" / "cobertura_terra"
AGUA_REPORT = SILVER_DIR / "mapbiomas" / "relatorio_qualidade_superficie_agua.json"
TI_PATH = SILVER_DIR / "territorio" / "terras_indigenas.parquet"
INDICATORS_PATH = GOLD_DIR / "indicadores_hidrograficos.parquet"
DETAIL_PATH = GOLD_DIR / "hidrografia_territorial.parquet"
NAMES_PATH = GOLD_DIR / "nomenclaturas_hidrograficas.parquet"
QUALITY_PATH = SILVER_DIR / "hidrografia" / "relatorio_qualidade_hidrografia.json"
MAX_COMPARACAO = 8

st.set_page_config(page_title="Território Vivo | Terras indígenas", page_icon="🌿", layout="wide")
st.title("Água e cobertura da terra nas terras indígenas")
st.caption("Consulta exploratória de dados públicos: ANA BHO6, MapBiomas Água, MapBiomas cobertura e uso, e limites da Funai.")

missing = [p for p in (INDICATORS_PATH, DETAIL_PATH, NAMES_PATH, TI_PATH, QUALITY_PATH) if not p.is_file()]
if missing:
    st.error("Não encontrei todas as camadas necessárias. Confira se o pipeline foi executado e se os caminhos abaixo existem.")
    for path in missing:
        st.code(str(path))
    st.stop()

try:
    indicators = painel_hidrografia.load_indicators(str(INDICATORS_PATH), versao(INDICATORS_PATH))
    quality = painel_hidrografia.load_quality(QUALITY_PATH)
except (OSError, ValueError) as exc:
    st.error(f"Não consegui ler os indicadores ou o relatório de qualidade: {exc}")
    st.stop()

if indicators.empty:
    st.warning("A tabela de indicadores não contém registros.")
    st.stop()

options = indicators.sort_values(["nome_ti", "codigo_ti"]).copy()
options["selecao"] = options["nome_ti"] + " — " + options["codigo_ti"] + " (" + options["ufs"] + ")"
labels = options["selecao"].tolist()
selected_label = st.sidebar.selectbox("Terra indígena", labels)
selected = options.loc[options["selecao"] == selected_label].iloc[0]
code = str(selected["codigo_ti"])
st.sidebar.caption("A seleção define a aba ‘Terra indígena’. As demais abas não dependem dela.")

tab_panorama, tab_ti, tab_comparacao, tab_cobertura, tab_qualidade = st.tabs(
    ["Panorama nacional", "Terra indígena", "Comparação entre TIs",
     "Uso e cobertura da terra", "Qualidade e método"]
)

with tab_panorama:
    sub_drenagem, sub_agua = st.tabs(["Drenagem", "Superfície de água"])
    with sub_drenagem:
        painel_hidrografia.render_nacional(options)
    with sub_agua:
        agua = painel_agua.carregar_agua(AGUA_GOLD_DIR, indicators)
        if agua:
            painel_agua.avisar_desatualizacao(agua)
            painel_agua.render_nacional(agua, TI_PATH)

with tab_ti:
    st.header(f"{selected['nome_ti']} ({selected['ufs']})")
    st.caption(f"Código da TI: {code}")
    sub_drenagem, sub_agua = st.tabs(["Drenagem", "Superfície de água"])
    with sub_drenagem:
        painel_hidrografia.render_territorio(
            selected, {"detail": DETAIL_PATH, "names": NAMES_PATH, "territory": TI_PATH}
        )
    with sub_agua:
        if agua:
            painel_agua.render_territorio(agua, code)
        else:
            st.info("Dados de superfície de água indisponíveis.")

with tab_comparacao:
    st.subheader("Compare territórios")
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
                st.info("Dados de superfície de água indisponíveis.")
    else:
        st.info("Selecione ao menos uma terra indígena para comparar.")

with tab_cobertura:
    painel_cobertura.render(COBERTURA_GOLD_DIR, TI_PATH)

with tab_qualidade:
    painel_hidrografia.render_qualidade(quality)
    if agua:
        painel_agua.render_qualidade(agua, AGUA_REPORT)

st.divider()
st.caption(
    "Fontes: ANA BHO6; MapBiomas Água, Coleção 5; MapBiomas cobertura e uso da terra, Coleção 11; limites "
    "territoriais da Funai. Somas entre TIs podem repetir feições em limites compartilhados ou territórios sobrepostos. Densidade de drenagem e superfície "
    "de água não medem dependência econômica nem disponibilidade hídrica."
)
