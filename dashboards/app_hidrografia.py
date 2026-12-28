"""Dashboard local para explorar a hidrografia por Terra Indígena."""

from __future__ import annotations

import math
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pydeck as pdk
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
GOLD_DIR = ROOT / "data" / "gold" / "hidrografia"
TI_PATH = ROOT / "data" / "silver" / "territorio" / "terras_indigenas.parquet"
INDICATORS_PATH = GOLD_DIR / "indicadores_hidrograficos.parquet"
DETAIL_PATH = GOLD_DIR / "hidrografia_territorial.parquet"
NAMES_PATH = GOLD_DIR / "nomenclaturas_hidrograficas.parquet"


@st.cache_data(show_spinner="Lendo indicadores...")
def load_indicators(path: str) -> pd.DataFrame:
    return pd.read_parquet(path)


@st.cache_data(show_spinner="Lendo nomes...")
def load_names(path: str, code: str) -> pd.DataFrame:
    return pd.read_parquet(path, filters=[("codigo_ti", "==", code)])


@st.cache_data(show_spinner="Lendo trechos da TI...")
def load_detail(path: str, code: str) -> gpd.GeoDataFrame:
    return gpd.read_parquet(path, filters=[("codigo_ti", "==", code)])


@st.cache_data(show_spinner="Lendo limite territorial...")
def load_territory(path: str, code: str) -> gpd.GeoDataFrame:
    return gpd.read_parquet(path, columns=["codigo_ti", "geometry"], filters=[("codigo_ti", "==", code)])


def _lines(geometries, *, color: list[int], name: str) -> list[dict]:
    result = []
    for geometry in geometries:
        if geometry is None or geometry.is_empty:
            continue
        parts = [geometry] if geometry.geom_type == "LineString" else list(geometry.geoms)
        for line in parts:
            if line.geom_type != "LineString" or len(line.coords) < 2:
                continue
            # PyDeck recebe coordenadas [longitude, latitude].
            result.append({
                "path": [[float(x), float(y)] for x, y, *_ in line.coords],
                "color": color,
                "layer_name": name,
            })
    return result


def _map_frame(territory: gpd.GeoDataFrame, detail: gpd.GeoDataFrame):
    outlines = []
    for geometry in territory.geometry:
        polygons = [geometry] if geometry.geom_type == "Polygon" else list(geometry.geoms)
        for polygon in polygons:
            coords = [[float(x), float(y)] for x, y, *_ in polygon.exterior.coords]
            if len(coords) >= 2:
                outlines.append({"path": coords, "color": [45, 60, 48], "layer_name": "Limite da TI"})
    streams = _lines(detail.geometry, color=[27, 126, 148], name="Trecho de drenagem")
    bounds = territory.total_bounds
    west, south, east, north = map(float, bounds)
    center_lon, center_lat = (west + east) / 2, (south + north) / 2
    span = max(east - west, north - south, 0.001)
    # Aproximação visual do zoom; não altera coordenadas nem medidas analíticas.
    zoom = max(3, min(13, math.log2(360 / span) - 1.5))
    return outlines, streams, center_lon, center_lat, zoom


def _format_number(value: float, decimals: int = 1) -> str:
    return f"{value:,.{decimals}f}".replace(",", "X").replace(".", ",").replace("X", ".")


st.set_page_config(page_title="Território Vivo | Hidrografia", page_icon="🌿", layout="wide")
st.title("Hidrografia nas terras indígenas")
st.caption("Consulta exploratória de trechos da ANA BHO6 recortados pelos polígonos da Funai.")

missing = [p for p in (INDICATORS_PATH, DETAIL_PATH, NAMES_PATH, TI_PATH) if not p.is_file()]
if missing:
    st.error("Não encontrei todas as camadas necessárias. Confira se o pipeline foi executado e se os caminhos abaixo existem.")
    for path in missing:
        st.code(str(path))
    st.stop()

try:
    indicators = load_indicators(str(INDICATORS_PATH))
except Exception as exc:
    st.exception(exc)
    st.stop()

if indicators.empty:
    st.warning("A tabela de indicadores não contém registros.")
    st.stop()

options = indicators.sort_values(["nome_ti", "codigo_ti"]).copy()
options["selecao"] = options.apply(
    lambda row: f"{row['nome_ti']} — {row['codigo_ti']} ({row['ufs']})",
    axis=1,
)
labels = options["selecao"].tolist()
selected_label = st.sidebar.selectbox("Terra indígena", labels)
selected = options.loc[options["selecao"] == selected_label].iloc[0]
code = str(selected["codigo_ti"])

st.sidebar.caption("As métricas descrevem a drenagem mapeada na BHO6 dentro do limite da TI.")

col1, col2, col3, col4 = st.columns(4)
col1.metric("Trechos mapeados", f"{int(selected['qtd_trechos']):,}".replace(",", "."))
col2.metric("Extensão mapeada", f"{_format_number(float(selected['extensao_km']))} km")
col3.metric("Trechos com nome", f"{int(selected['qtd_trechos_nomeados']):,}".replace(",", "."))
pct = selected["percentual_extensao_nomeada"]
col4.metric("Extensão nomeada", "—" if pd.isna(pct) else f"{_format_number(float(pct))}%")

status = str(selected["status_hidrografia"])
if status == "SEM_DRENAGEM_MAPEADA":
    st.info("Nenhum trecho linear da BHO6 foi encontrado dentro deste polígono. Isso não comprova ausência de água no território.")

names = load_names(str(NAMES_PATH), code)
detail = load_detail(str(DETAIL_PATH), code)
territory = load_territory(str(TI_PATH), code)

left, right = st.columns([1.7, 1])
with left:
    st.subheader("Trechos dentro da TI")
    if territory.empty:
        st.warning("O limite da TI não foi encontrado na camada Silver territorial.")
    else:
        outlines, streams, lon, lat, zoom = _map_frame(territory, detail)
        layers = [
            pdk.Layer(
                "PathLayer",
                data=outlines,
                get_path="path",
                get_color="color",
                width_scale=2,
                width_min_pixels=2,
                get_width=2,
                pickable=False,
            ),
            pdk.Layer(
                "PathLayer",
                data=streams,
                get_path="path",
                get_color="color",
                width_scale=1,
                width_min_pixels=1,
                get_width=2,
                pickable=True,
                auto_highlight=True,
            ),
        ]
        st.pydeck_chart(pdk.Deck(
            layers=layers,
            initial_view_state=pdk.ViewState(
                longitude=lon, latitude=lat, zoom=zoom, pitch=0, bearing=0,
            ),
            tooltip={"text": "{layer_name}"},
            map_style=None,
        ), width='stretch')
    st.caption(
        f"Área territorial: {_format_number(float(selected['area_calculada_ha']))} ha · "
        f"Densidade: {_format_number(float(selected['densidade_km_por_km2']), 3)} km/km²"
    )

with right:
    st.subheader("Nomenclaturas registradas")
    if names.empty:
        st.write("Nenhum nome hidrográfico disponível para os trechos encontrados.")
    else:
        shown = names.sort_values(["extensao_km", "qtd_trechos"], ascending=False).rename(columns={
            "nome_hidrografico": "Nome na fonte",
            "qtd_trechos": "Trechos",
            "extensao_km": "Extensão (km)",
        })
        st.dataframe(
            shown[["Nome na fonte", "Trechos", "Extensão (km)"]].style.format(
                {"Extensão (km)": lambda x: _format_number(float(x), 2)}
            ),
            hide_index=True,
            width="stretch",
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

st.divider()
st.caption(
    "Fonte: ANA BHO6 e limites territoriais da Funai. Extensões somadas entre TIs podem repetir trechos "
    "em limites compartilhados ou territórios sobrepostos. Densidade não mede dependência econômica "
    "nem disponibilidade de água."
)
