"""Dashboard local para explorar a hidrografia por Terra Indígena."""

from __future__ import annotations

import json
import math
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pydeck as pdk
import shapely
import streamlit as st
from pydeck.bindings.json_tools import default_serialize

ROOT = Path(__file__).resolve().parents[1]
GOLD_DIR = ROOT / "data" / "gold" / "hidrografia"
TI_PATH = ROOT / "data" / "silver" / "territorio" / "terras_indigenas.parquet"
INDICATORS_PATH = GOLD_DIR / "indicadores_hidrograficos.parquet"
DETAIL_PATH = GOLD_DIR / "hidrografia_territorial.parquet"
NAMES_PATH = GOLD_DIR / "nomenclaturas_hidrograficas.parquet"
QUALITY_PATH = ROOT / "data" / "silver" / "hidrografia" / "relatorio_qualidade_hidrografia.json"

# Territórios mantidos em cache. Limita a memória quando muitas TIs são visitadas.
CACHED_TIS = 8
# Ajuste do zoom em relação ao vão da geometria: a TI ou o trecho em foco cabe inteiro no mapa.
ZOOM_OFFSET = -0.5


# `version` (data de modificação) invalida o cache quando o pipeline republica os arquivos.
def _version(path: Path) -> int:
    return path.stat().st_mtime_ns


@st.cache_data(show_spinner="Lendo indicadores...", max_entries=1)
def load_indicators(path: str, version: int) -> pd.DataFrame:
    return pd.read_parquet(path)


@st.cache_data(show_spinner="Lendo nomes...", max_entries=CACHED_TIS)
def load_names(path: str, version: int, code: str) -> pd.DataFrame:
    return pd.read_parquet(path, filters=[("codigo_ti", "==", code)])


@st.cache_data(show_spinner="Lendo trechos da TI...", max_entries=CACHED_TIS)
def load_detail(path: str, version: int, code: str) -> gpd.GeoDataFrame:
    return gpd.read_parquet(path, filters=[("codigo_ti", "==", code)])


@st.cache_data(show_spinner="Lendo limite territorial...", max_entries=CACHED_TIS)
def load_territory(path: str, version: int, code: str) -> gpd.GeoDataFrame:
    return gpd.read_parquet(path, columns=["codigo_ti", "geometry"], filters=[("codigo_ti", "==", code)])


@st.cache_data(show_spinner="Preparando mapa...", max_entries=CACHED_TIS)
def load_streams(path: str, version: int, code: str) -> list[dict]:
    return _lines(load_detail(path, version, code))


def _load_quality(path: Path) -> dict:
    report = json.loads(path.read_text(encoding="utf-8"))
    return report.get("qualidade", report)


def _paths(geometries) -> tuple[list[list], np.ndarray]:
    """Separa as partes lineares em caminhos [lon, lat] e informa a geometria de origem."""
    parts, source = shapely.get_parts(geometries, return_index=True)
    # Seis casas decimais (cerca de 0,1 m) bastam para o desenho e reduzem o envio ao navegador.
    coords = np.round(shapely.get_coordinates(parts), 6)
    ends = np.cumsum(shapely.get_num_coordinates(parts))
    return [path.tolist() for path in np.split(coords, ends[:-1])], source


def _lines(detail: gpd.GeoDataFrame) -> list[dict]:
    """Converte cada parte linear em caminho com atributos para o tooltip."""
    paths, source = _paths(detail.geometry.to_numpy())
    attributes = pd.DataFrame({
        "nome": detail["nome_hidrografico"].fillna("Sem nome na fonte"),
        "comprimento_km": detail["comprimento_km"].round(2),
        "ordem_strahler": detail["nustrahler"].astype("Int64").astype("string").fillna("Sem informação"),
        "cotrecho": detail["cotrecho"].astype(str),
    }).iloc[source].to_dict("records")
    return [{"path": path, **row} for path, row in zip(paths, attributes)]


def _outlines(territory: gpd.GeoDataFrame) -> list[dict]:
    """Contornos externos e internos: há TIs com áreas excluídas do polígono."""
    paths, _ = _paths(shapely.boundary(territory.geometry.to_numpy()))
    return [{"path": path} for path in paths]


def _view_state(bounds) -> pdk.ViewState:
    """Enquadramento apenas visual; não altera coordenadas nem medidas analíticas."""
    west, south, east, north = map(float, bounds)
    span = max(east - west, north - south, 0.001)
    return pdk.ViewState(
        longitude=(west + east) / 2,
        latitude=(south + north) / 2,
        zoom=max(5, min(13, math.log2(360 / span) + ZOOM_OFFSET)),
        pitch=0,
        bearing=0,
    )


class _CompactDeck(pdk.Deck):
    """O PyDeck indenta o JSON; em TIs grandes, os espaços superam os próprios dados."""

    def to_json(self) -> str:
        return json.dumps(self, sort_keys=True, default=default_serialize, separators=(",", ":"))


def _format_number(value: float, decimals: int = 1) -> str:
    return f"{value:,.{decimals}f}".replace(",", "X").replace(".", ",").replace("X", ".")


st.set_page_config(page_title="Território Vivo | Hidrografia", page_icon="🌿", layout="wide")
st.title("Hidrografia nas terras indígenas")
st.caption("Consulta exploratória de trechos da ANA BHO6 recortados pelos polígonos da Funai.")

missing = [p for p in (INDICATORS_PATH, DETAIL_PATH, NAMES_PATH, TI_PATH, QUALITY_PATH) if not p.is_file()]
if missing:
    st.error("Não encontrei todas as camadas necessárias. Confira se o pipeline foi executado e se os caminhos abaixo existem.")
    for path in missing:
        st.code(str(path))
    st.stop()

try:
    indicators = load_indicators(str(INDICATORS_PATH), _version(INDICATORS_PATH))
    quality = _load_quality(QUALITY_PATH)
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

st.sidebar.caption("As métricas descrevem a drenagem mapeada na BHO6 dentro do limite da TI.")

col1, col2, col3, col4 = st.columns(4)
col1.metric("Trechos mapeados", _format_number(int(selected['qtd_trechos']), 0))
col2.metric("Extensão mapeada", f"{_format_number(float(selected['extensao_km']))} km")
col3.metric("Trechos com nome", _format_number(int(selected['qtd_trechos_nomeados']), 0))
pct = selected["percentual_extensao_nomeada"]
col4.metric("Extensão nomeada", "—" if pd.isna(pct) else f"{_format_number(float(pct))}%")

status = str(selected["status_hidrografia"])
if status == "SEM_DRENAGEM_MAPEADA":
    st.info("Nenhum trecho linear da BHO6 foi encontrado dentro deste polígono. Isso não comprova ausência de água no território.")

try:
    detail_version = _version(DETAIL_PATH)
    names = load_names(str(NAMES_PATH), _version(NAMES_PATH), code)
    detail = load_detail(str(DETAIL_PATH), detail_version, code)
    streams = load_streams(str(DETAIL_PATH), detail_version, code)
    territory = load_territory(str(TI_PATH), _version(TI_PATH), code)
except (OSError, ValueError) as exc:
    st.error(f"Não consegui ler as camadas desta TI: {exc}")
    st.stop()

# A publicação é atômica por arquivo, não entre arquivos.
if len(detail) != int(selected["qtd_trechos"]):
    st.warning(
        "Os indicadores e os trechos desta TI divergem e podem vir de execuções diferentes. "
        "Reexecute a etapa Gold do pipeline."
    )

tab_panorama, tab_visao, tab_comparacao, tab_qualidade = st.tabs([
    "Panorama nacional", "Visão territorial", "Comparação entre TIs", "Qualidade dos dados"
])

with tab_panorama:
    st.subheader("Drenagem mapeada nas terras indígenas")
    has_drainage = options["qtd_trechos"].fillna(0).gt(0)
    total_tis = len(options)
    tis_with_drainage = int(has_drainage.sum())
    tis_without_drainage = total_tis - tis_with_drainage
    mapped_length = float(options["extensao_km"].fillna(0).sum())
    p1, p2, p3, p4 = st.columns(4)
    p1.metric("TIs analisadas", _format_number(total_tis, 0))
    p2.metric(
        "Com drenagem mapeada",
        _format_number(tis_with_drainage, 0),
        f"{_format_number(tis_with_drainage / total_tis * 100)}%",
    )
    p3.metric("Sem drenagem mapeada", _format_number(tis_without_drainage, 0))
    p4.metric("Extensão somada nas TIs", f"{_format_number(mapped_length)} km")
    st.caption(
        "‘Sem drenagem mapeada’ significa que nenhum trecho linear da BHO6 foi encontrado no polígono. "
        "Não comprova ausência de rios ou de água. A extensão soma os recortes por TI e pode contar "
        "trechos compartilhados ou territórios sobrepostos mais de uma vez."
    )
    left, right = st.columns(2)
    without = options.loc[~has_drainage, ["nome_ti", "codigo_ti", "ufs", "area_calculada_ha"]].copy()
    without = without.sort_values(["nome_ti", "codigo_ti"]).rename(columns={
        "nome_ti": "Terra indígena", "codigo_ti": "Código", "ufs": "UF(s)",
        "area_calculada_ha": "Área (ha)",
    })
    top = options.sort_values("extensao_km", ascending=False).head(10)[
        ["nome_ti", "codigo_ti", "ufs", "extensao_km", "qtd_trechos"]
    ].rename(columns={
        "nome_ti": "Terra indígena", "codigo_ti": "Código", "ufs": "UF(s)",
        "extensao_km": "Extensão (km)", "qtd_trechos": "Trechos",
    })
    with left:
        st.markdown("**TIs sem trecho linear encontrado**")
        if without.empty:
            st.write("Todas as TIs têm ao menos um trecho linear mapeado.")
        else:
            st.dataframe(without, hide_index=True, width="stretch")
    with right:
        st.markdown("**10 TIs com maior extensão mapeada**")
        st.dataframe(top, hide_index=True, width="stretch")
    st.download_button(
        "Baixar indicadores de todas as TIs (CSV)",
        data=options.drop(columns="selecao").to_csv(index=False).encode("utf-8-sig"),
        file_name="indicadores_hidrograficos_todas_as_tis.csv",
        mime="text/csv",
    )

with tab_visao:
    st.subheader("Trechos dentro da TI")
    focus_key = f"focus_cotrecho_{code}"
    focus_error_key = f"focus_error_{code}"
    with st.form(key=f"focus_form_{code}"):
        focus_input = st.text_input(
            "Aproximar um trecho pelo código cotrecho",
            placeholder="Cole aqui o código da coluna ‘Código do trecho’",
            key=f"focus_input_{code}",
        )
        focus_submitted = st.form_submit_button("Aproximar trecho")
    cotrechos = detail["cotrecho"].astype(str)
    if focus_submitted:
        candidate = focus_input.strip()
        if cotrechos.eq(candidate).any():
            st.session_state[focus_key] = candidate
            st.session_state.pop(focus_error_key, None)
        else:
            st.session_state.pop(focus_key, None)
            st.session_state[focus_error_key] = (
                "Não encontrei esse cotrecho nesta TI. Confira o código na tabela de trechos abaixo."
                if candidate else "Informe um cotrecho para aproximar."
            )
    if st.session_state.get(focus_error_key):
        st.warning(st.session_state[focus_error_key])

    focus_value = st.session_state.get(focus_key)
    focused_detail = detail.loc[cotrechos.eq(focus_value)]
    if not focused_detail.empty:
        st.caption(f"Foco no trecho {focus_value}, destacado em vermelho.")
        if st.button("Limpar aproximação", key=f"clear_focus_{code}"):
            st.session_state.pop(focus_key, None)
            st.rerun()

    if territory.empty:
        st.warning("O limite da TI não foi encontrado na camada Silver territorial.")
    else:
        layers = [
            pdk.Layer(
                "PathLayer",
                data=_outlines(territory),
                get_path="path",
                get_color=[45, 60, 48],
                width_scale=2,
                width_min_pixels=2,
                get_width=2,
                pickable=False,
            ),
            pdk.Layer(
                "PathLayer",
                data=streams,
                get_path="path",
                get_color=[27, 126, 148],
                width_scale=1,
                width_min_pixels=1,
                get_width=2,
                pickable=True,
                auto_highlight=True,
            ),
        ]
        view_state = _view_state(territory.total_bounds)
        if not focused_detail.empty:
            view_state = _view_state(focused_detail.total_bounds)
            layers.append(pdk.Layer(
                "PathLayer",
                data=_lines(focused_detail),
                get_path="path",
                get_color=[224, 75, 64],
                width_scale=2,
                width_min_pixels=4,
                get_width=4,
                pickable=True,
                auto_highlight=True,
            ))
        st.pydeck_chart(_CompactDeck(
            layers=layers,
            initial_view_state=view_state,
            tooltip={"text": "{nome}\nExtensão: {comprimento_km} km\nStrahler: {ordem_strahler}\nTrecho: {cotrecho}"},
            map_style=None,
        ), width="stretch")
    st.caption(
        f"Área territorial: {_format_number(float(selected['area_calculada_ha']))} ha · "
        f"Densidade: {_format_number(float(selected['densidade_km_por_km2']), 3)} km/km²"
    )

    st.subheader("Nomenclaturas registradas")
    if names.empty:
        st.write("Nenhum nome hidrográfico disponível para os trechos encontrados.")
    else:
        shown = names.sort_values(["extensao_km", "qtd_trechos"], ascending=False).rename(columns={
            "nome_hidrografico": "Nome na fonte",
            "qtd_trechos": "Trechos",
            "extensao_km": "Extensão (km)",
        })
        name_table = shown[["Nome na fonte", "Trechos", "Extensão (km)"]]
        st.dataframe(
            name_table.style.format(
                {"Extensão (km)": lambda x: _format_number(float(x), 2)}
            ),
            hide_index=True,
            width="stretch",
        )
        st.download_button(
            "Baixar nomenclaturas desta TI (CSV)",
            data=name_table.to_csv(index=False).encode("utf-8-sig"),
            file_name=f"nomenclaturas_ti_{code}.csv",
            mime="text/csv",
            key="download_names",
        )
    st.caption(f"{int(selected['qtd_nomes_distintos'])} rótulos distintos. Rótulos iguais não garantem rios únicos.")

    with st.expander("Tabela de trechos"):
        if detail.empty:
            st.write("Não há trechos lineares mapeados para esta TI.")
        else:
            table = detail.drop(columns="geometry").rename(columns={
                "cotrecho": "Código do trecho",
                "cocursodag": "Código do curso d'água",
                "cobacia": "Código da bacia",
                "nustrahler": "Ordem de Strahler",
                "nome_hidrografico": "Nome na fonte",
                "comprimento_km": "Extensão dentro da TI (km)",
                "dsversao": "Versão da base",
            })
            st.dataframe(table, hide_index=True, width="stretch")
            st.download_button(
                "Baixar trechos desta TI (CSV)",
                data=table.to_csv(index=False).encode("utf-8-sig"),
                file_name=f"trechos_hidrograficos_ti_{code}.csv",
                mime="text/csv",
                key="download_details",
            )
with tab_comparacao:
    st.subheader("Compare indicadores entre territórios")
    compare_labels = st.multiselect(
        "Selecione até 8 terras indígenas",
        labels,
        default=[selected_label],
        max_selections=8,
        key="comparacao_tis",
    )
    if compare_labels:
        comparison = options.loc[options["selecao"].isin(compare_labels)].copy()
        comparison = comparison.sort_values("extensao_km", ascending=False)
        # Há TIs homônimas: o código no eixo impede que suas barras sejam empilhadas.
        st.bar_chart(
            comparison.assign(rotulo=comparison["codigo_ti"] + " · " + comparison["nome_ti"]),
            x="rotulo",
            y="extensao_km",
            horizontal=True,
            sort="-extensao_km",
            # Com horizontal=True, os rótulos acompanham as colunas x e y, não os eixos da tela.
            x_label="",
            y_label="Extensão mapeada (km)",
        )
        display = comparison[[
            "nome_ti", "codigo_ti", "ufs", "qtd_trechos", "extensao_km",
            "percentual_extensao_nomeada", "densidade_km_por_km2", "status_hidrografia",
        ]].rename(columns={
            "nome_ti": "Terra indígena", "codigo_ti": "Código", "ufs": "UF(s)",
            "qtd_trechos": "Trechos", "extensao_km": "Extensão (km)",
            "percentual_extensao_nomeada": "Extensão nomeada (%)",
            "densidade_km_por_km2": "Densidade (km/km²)", "status_hidrografia": "Situação",
        })
        st.dataframe(display, hide_index=True, width="stretch")
        st.download_button(
            "Baixar comparação selecionada (CSV)",
            data=display.to_csv(index=False).encode("utf-8-sig"),
            file_name="comparacao_hidrografia_tis.csv",
            mime="text/csv",
            key="download_comparison",
        )
        st.caption("As medidas são calculadas dentro de cada TI. Extensões entre territórios podem repetir trechos compartilhados.")
    else:
        st.info("Selecione ao menos uma terra indígena para comparar.")

with tab_qualidade:
    st.subheader("Cobertura e limitações da fonte")
    total = int(quality["rows"])
    named = total - int(quality["missing_names"])
    q1, q2, q3, q4 = st.columns(4)
    q1.metric("Trechos na BHO6", _format_number(total, 0))
    q2.metric("Com rótulo normalizado", _format_number(named, 0))
    q3.metric("Sem rótulo normalizado", _format_number(int(quality['missing_names']), 0))
    q4.metric("Completude nominal", f"{_format_number(named / total * 100)}%" if total else "—")
    st.caption(
        "A Silver prioriza noriocomp e usa nooriginal como alternativa. Valores vazios, espaços e o texto 'NULL' "
        "são tratados como ausentes; por isso a contagem pode diferir da inspeção bruta da fonte."
    )
    st.progress(named / total if total else 0, text="Proporção de trechos com rótulo hidrográfico disponível")
    st.write(
        f"A camada contém {_format_number(int(quality['coastline_rows']), 0)} feições classificadas como linha de costa. "
        "Elas permanecem na Silver e são excluídas dos indicadores territoriais de drenagem."
    )
    warnings = quality.get("warnings", [])
    if warnings:
        st.markdown("**Ressalvas registradas na ingestão**")
        for warning in warnings:
            st.write(f"- {warning}")
    st.info(
        "A ausência de nome ou de trecho mapeado representa uma lacuna de informação da fonte. "
        "Não comprova ausência de rios ou de água no território."
    )

st.divider()
st.caption(
    "Fonte: ANA BHO6 e limites territoriais da Funai. Extensões somadas entre TIs podem repetir trechos "
    "em limites compartilhados ou territórios sobrepostos. Densidade não mede dependência econômica "
    "nem disponibilidade de água."
)
