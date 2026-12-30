"""Caminhos, cargas compartilhadas entre páginas e persistência de filtros."""

from __future__ import annotations

import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
import streamlit as st

from design_system.components import estado
from territorio_vivo.alertas_desmatamento.contrato import GOLD_FILES as ALERTAS_FILES
from territorio_vivo.alertas_desmatamento.contrato import GOLD_REPORT as ALERTAS_REPORT
from territorio_vivo.cobertura_terra.contrato import GOLD_FILES as COBERTURA_FILES
from territorio_vivo.cobertura_terra.contrato import GOLD_REPORT as COBERTURA_REPORT
from ui_comum import avisos_de_consistencia, listar_analises, versao

ROOT = Path(__file__).resolve().parents[1]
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

# Páginas, relativas a app.py. O nome do arquivo é a própria URL.
PAGINAS = {
    "Explorar": [
        ("paginas/panorama_nacional.py", "Panorama nacional"),
        ("paginas/territorios.py", "Territórios"),
        ("paginas/comparacao_territorial.py", "Comparação territorial"),
    ],
    "Analisar": [
        ("paginas/recursos_hidricos.py", "Recursos hídricos"),
        ("paginas/uso_e_cobertura.py", "Uso e cobertura da terra"),
        ("paginas/monitoramento_ambiental.py", "Monitoramento ambiental"),
    ],
    "Conhecer": [
        ("paginas/fontes_e_metodologia.py", "Fontes e metodologia"),
        ("paginas/qualidade_dos_dados.py", "Qualidade dos dados"),
        ("paginas/sobre_o_projeto.py", "Sobre o projeto"),
    ],
}


def link(pagina: str, rotulo: str) -> None:
    st.page_link(pagina, label=rotulo, icon=":material/arrow_forward:")


# --- filtros ----------------------------------------------------------------

_PREFIXO = "filtro_"


def preservar_filtros() -> None:
    """O Streamlit descarta o estado de widgets fora da tela; reatribuir o mantém entre páginas."""
    for chave in list(st.session_state):
        if str(chave).startswith(_PREFIXO):
            st.session_state[chave] = st.session_state[chave]


def filtro(nome: str, padrao, opcoes=None, *, multiplo: bool = False) -> str:
    """Chave de um filtro persistente, com valor inicial válido para as opções atuais."""
    chave = _PREFIXO + nome
    if opcoes is not None and chave in st.session_state:
        if multiplo:
            st.session_state[chave] = [v for v in st.session_state[chave] if v in opcoes]
        elif st.session_state[chave] not in opcoes:
            del st.session_state[chave]
    st.session_state.setdefault(chave, padrao)
    return chave


def limpar(*nomes: str) -> None:
    """Callback: devolve os filtros ao valor inicial."""
    for nome in nomes:
        st.session_state.pop(_PREFIXO + nome, None)


def botao_limpar(*nomes: str, chave: str, rotulo: str = "Limpar filtros") -> None:
    st.button(rotulo, key=chave, on_click=limpar, args=nomes, icon=":material/filter_alt_off:")


def definir(nome: str, valor) -> None:
    st.session_state[_PREFIXO + nome] = valor


def visao(nome: str, rotulo: str, opcoes: list[str]) -> str:
    """Subdivisão local: só a visão escolhida é montada (abas montariam todas)."""
    return st.radio(rotulo, opcoes, horizontal=True, key=filtro(nome, opcoes[0], opcoes),
                    label_visibility="collapsed")


# --- territórios e estudos piloto -------------------------------------------

def por_codigo(tabela: pd.DataFrame) -> dict[str, str]:
    """Código -> rótulo "nome — código (UF)". A seleção é guardada pelo código: há homônimas."""
    return dict(zip(tabela["codigo_ti"].astype(str), tabela["selecao"]))


def rotular(tabela: pd.DataFrame) -> pd.DataFrame:
    saida = tabela.sort_values(["nome_ti", "codigo_ti"]).copy()
    saida["selecao"] = saida["nome_ti"] + " — " + saida["codigo_ti"] + " (" + saida["ufs"] + ")"
    return saida


@st.cache_data(show_spinner="Lendo territórios...", max_entries=1)
def _ler_territorios(caminho: str, versao_arquivo: int) -> pd.DataFrame:
    tabela = gpd.read_parquet(caminho).drop(columns="geometry")
    colunas = ["codigo_ti", "nome_ti", "ufs", "area_calculada_ha", "fase_administrativa"]
    return rotular(tabela[[c for c in colunas if c in tabela]].astype({"codigo_ti": str}))


def territorios() -> pd.DataFrame | None:
    """Atributos das TIs na Silver territorial; None quando não há o que exibir."""
    if not TI_PATH.is_file():
        estado("nao_processado", "A camada territorial ainda não foi gerada (PoC 001). "
                                 "Execute `python -m territorio_vivo.pipeline`.")
        return None
    try:
        return _ler_territorios(str(TI_PATH), versao(TI_PATH))
    except (OSError, ValueError, KeyError) as exc:
        estado("falha", f"Não consegui ler a camada territorial: {exc}")
        return None


@st.cache_data(show_spinner="Preparando limites...", max_entries=1)
def geometrias_nacionais(caminho: str, versao_arquivo: int) -> gpd.GeoDataFrame:
    tis = gpd.read_parquet(caminho, columns=["codigo_ti", "geometry"])
    tis["codigo_ti"] = tis["codigo_ti"].astype(str)
    tis = tis.to_crs(4326)
    # Simplificação e arredondamento (cerca de 10 m) exclusivamente para visualização.
    simplificadas = tis.geometry.simplify(0.005, preserve_topology=True)
    tis["geometry"] = shapely.transform(simplificadas.to_numpy(), lambda c: np.round(c, 4))
    return tis


TEMAS_PILOTO = (
    (COBERTURA_GOLD_DIR, COBERTURA_REPORT, COBERTURA_FILES, {"colecao", "classes"},
     "Uso e cobertura da terra", "paginas/uso_e_cobertura.py"),
    (ALERTAS_GOLD_DIR, ALERTAS_REPORT, ALERTAS_FILES, {"indicadores", "alertas_distintos"},
     "Monitoramento ambiental", "paginas/monitoramento_ambiental.py"),
)


def estudos_piloto() -> dict[str, dict]:
    """TIs com análise publicada, lidas somente dos relatórios de execução."""
    estudos: dict[str, dict] = {}
    for gold, relatorio, arquivos, chaves, tema, pagina in TEMAS_PILOTO:
        analises, _ = listar_analises(gold, relatorio, arquivos, chaves)
        for analise in analises.values():
            codigo = str(analise["codigo_ti"])
            estudo = estudos.setdefault(codigo, {"nome": analise["nome_ti"], "temas": {}})
            estudo["temas"][tema] = pagina
    return estudos


def nomes_piloto(estudos: dict[str, dict], tema: str) -> str:
    nomes = sorted({e["nome"] for e in estudos.values() if tema in e["temas"]})
    return ", ".join(nomes)


# --- hidrografia ------------------------------------------------------------

def hidrografia() -> tuple | None:
    """Indicadores, qualidade e opções de seleção; None quando não há o que exibir."""
    import painel_hidrografia

    ausentes = [p for p in (INDICATORS_PATH, DETAIL_PATH, NAMES_PATH, TI_PATH, QUALITY_PATH)
                if not p.is_file()]
    if ausentes:
        # Nenhum produto da Gold: o pipeline não rodou. Só parte ausente: arquivo indisponível.
        nunca = not any(p.is_file() for p in (INDICATORS_PATH, DETAIL_PATH, NAMES_PATH))
        estado(
            "nao_processado" if nunca else "indisponivel",
            "Não encontrei todas as camadas da hidrografia (PoC 002). "
            "Execute `python -m territorio_vivo.hidrografia`.",
        )
        with st.expander("Caminhos esperados, a partir da raiz do projeto"):
            st.code("\n".join(p.relative_to(ROOT).as_posix() for p in ausentes), language=None)
        return None
    try:
        indicadores = painel_hidrografia.load_indicators(str(INDICATORS_PATH), versao(INDICATORS_PATH))
        qualidade = painel_hidrografia.load_quality(QUALITY_PATH)
        relatorio = json.loads(HIDRO_REPORT.read_text(encoding="utf-8")) if HIDRO_REPORT.is_file() else {}
    except (OSError, ValueError) as exc:
        estado("falha", f"Não consegui ler os indicadores ou os relatórios da hidrografia: {exc}")
        return None
    if indicadores.empty:
        estado("sem_cobertura", "A tabela de indicadores não contém registros.")
        return None
    for aviso in avisos_de_consistencia(GOLD_DIR, relatorio):
        estado("inconsistente", f"Hidrografia: {aviso}")
    return indicadores, qualidade, rotular(indicadores)
