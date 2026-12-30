"""Painéis da drenagem BHO6 (PoC 002)."""

from __future__ import annotations

import json
from functools import partial
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pydeck as pdk
import shapely
import streamlit as st

from design_system import tokens
from design_system.charts import grafico_barras
from design_system.components import (
    Indicador, cabecalho_secao, estado, ficha, fundamentacao, grupo_indicadores, metadados, tabela,
    titulo_componente,
)
from design_system.maps import (
    ESTILO_BASE, CompactDeck, camada_limite_ti, dica, enquadrar, feicao_selecionada, legenda, rgb,
)
from contexto import botao_limpar, filtro
from ui_comum import (
    ROTULOS, baixar_csv, estilizar, formatar, link_documento, preparar, versao,
)

# Territórios mantidos em cache. Limita a memória quando muitas TIs são visitadas.
CACHED_TIS = 8

COR_DRENAGEM = rgb(tokens.AGUA)
COR_FOCO = rgb(tokens.FEICAO_SELECIONADA)
FONTE = "ANA BHO6 e limites da Funai"
METODO = "docs/poc-002-hidrografia.md"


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


def load_quality(path: Path) -> dict:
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
        "comprimento_km": detail["comprimento_km"].map(lambda x: formatar(x, 2)),
        "ordem_strahler": detail["nustrahler"].astype("Int64").astype("string").fillna("Sem informação"),
        "cotrecho": detail["cotrecho"].astype(str),
    }).iloc[source].to_dict("records")
    return [{"path": path, **row} for path, row in zip(paths, attributes)]


def _outlines(territory: gpd.GeoDataFrame) -> list[dict]:
    """Contornos externos e internos: há TIs com áreas excluídas do polígono."""
    paths, _ = _paths(shapely.boundary(territory.geometry.to_numpy()))
    return [{"path": path} for path in paths]


def sintese(options: pd.DataFrame) -> Indicador:
    """Soma nacional dos recortes por TI; usada no panorama e na análise de drenagem."""
    return Indicador("Extensão somada nas TIs",
                     formatar(float(options["extensao_km"].fillna(0).sum()), 1, " km"))


def render_nacional(options: pd.DataFrame) -> None:
    cabecalho_secao("Drenagem mapeada nas terras indígenas")
    has_drainage = options["qtd_trechos"].fillna(0).gt(0)
    total_tis = len(options)
    tis_with_drainage = int(has_drainage.sum())
    grupo_indicadores([
        Indicador("TIs analisadas", formatar(total_tis, 0)),
        Indicador("Com drenagem mapeada", formatar(tis_with_drainage, 0),
                  f"{formatar(tis_with_drainage / total_tis * 100)}% das TIs"),
        Indicador("Sem drenagem mapeada", formatar(total_tis - tis_with_drainage, 0)),
        sintese(options),
    ])
    metadados(fonte=FONTE, territorio="Terras indígenas do país", metodo=METODO)
    st.caption(
        "‘Sem drenagem mapeada’ significa que nenhum trecho linear da BHO6 foi encontrado no polígono. "
        "Não comprova ausência de rios ou de água. A extensão soma os recortes por TI e pode contar "
        "trechos compartilhados ou territórios sobrepostos mais de uma vez."
    )
    casas = {"area_calculada_ha": 1, "extensao_km": 1, "qtd_trechos": 0}
    titulo_componente("10 TIs com maior extensão mapeada")
    columns = ["nome_ti", "codigo_ti", "ufs", "extensao_km", "qtd_trechos"]
    top = options.sort_values("extensao_km", ascending=False).head(10)
    tabela(estilizar(top, columns, casas))
    with st.expander("TIs sem trecho linear e exportação"):
        without = options.loc[~has_drainage].sort_values(["nome_ti", "codigo_ti"])
        if without.empty:
            st.write("Todas as TIs têm ao menos um trecho linear mapeado.")
        else:
            columns = ["nome_ti", "codigo_ti", "ufs", "area_calculada_ha"]
            tabela(estilizar(without, columns, casas))
        export = options.drop(columns="selecao")
        baixar_csv(
            "Baixar indicadores de drenagem de todas as TIs (CSV)",
            preparar(export, list(export.columns)),
            "indicadores_hidrograficos_todas_as_tis.csv",
            "download_hidro_all",
        )


def render_territorio(selected: pd.Series, paths: dict[str, Path]) -> None:
    code = str(selected["codigo_ti"])
    try:
        detail_version = versao(paths["detail"])
        names = load_names(str(paths["names"]), versao(paths["names"]), code)
        detail = load_detail(str(paths["detail"]), detail_version, code)
        streams = load_streams(str(paths["detail"]), detail_version, code)
        territory = load_territory(str(paths["territory"]), versao(paths["territory"]), code)
    except (OSError, ValueError) as exc:
        estado("falha", f"Não consegui ler as camadas desta TI: {exc}")
        return

    # A publicação é atômica por arquivo, não entre arquivos.
    if len(detail) != int(selected["qtd_trechos"]):
        estado(
            "inconsistente",
            "Os indicadores e os trechos desta TI divergem e podem vir de execuções diferentes. "
            "Reexecute a etapa Gold do pipeline.",
        )
    mapa, indicadores = st.columns([2, 1])
    with indicadores:
        grupo_indicadores([
            Indicador("Trechos mapeados", formatar(selected["qtd_trechos"], 0)),
            Indicador("Extensão mapeada", formatar(selected["extensao_km"], 1, " km")),
            Indicador("Trechos com nome", formatar(selected["qtd_trechos_nomeados"], 0)),
            Indicador("Extensão nomeada", formatar(
                selected["percentual_extensao_nomeada"], 1, "%", ausente="Não se aplica")),
            Indicador("Densidade (km/km²)", formatar(selected["densidade_km_por_km2"], 3)),
        ])
        if str(selected["status_hidrografia"]) == "SEM_DRENAGEM_MAPEADA":
            estado("sem_cobertura", "Nenhum trecho linear da BHO6 foi encontrado dentro deste "
                   "polígono. Isso não comprova ausência de água no território.")
        metadados(fonte=FONTE, territorio=f"{selected['nome_ti']} ({code})")
    with mapa:
        _mapa(code, detail, streams, territory)
    _nomenclaturas(code, names, selected)
    _trechos(code, detail)
    with fundamentacao():
        st.markdown(
            "Trechos lineares da ANA BHO6 recortados pelo limite da TI, com medidas geodésicas. Os nomes são "
            "os da fonte e não garantem rios únicos. A densidade é extensão cartografada por área e não mede "
            f"disponibilidade hídrica. Método completo em {link_documento(METODO)}."
        )


def _foco(code: str) -> tuple[str, str]:
    """Chaves do trecho em foco e do contador que descarta a seleção antiga da tabela."""
    return f"focus_cotrecho_{code}", f"gen_trechos_{code}"


def _definir_foco(code: str, cotrecho: str | None, *, origem_tabela: bool = False) -> None:
    foco, geracao = _foco(code)
    if cotrecho is None:
        st.session_state.pop(foco, None)
    else:
        st.session_state[foco] = cotrecho
    st.session_state.pop(f"focus_error_{code}", None)
    if not origem_tabela:
        # A marcação da tabela não pode apontar para um trecho diferente do mapa.
        st.session_state[geracao] = st.session_state.get(geracao, 0) + 1


def _clicar_no_mapa(code: str, chave: str) -> None:
    trecho = feicao_selecionada(st.session_state.get(chave), "trechos")
    if trecho:
        _definir_foco(code, str(trecho["cotrecho"]))


def _selecionar_na_tabela(code: str, chave: str, cotrechos: list[str]) -> None:
    linhas = st.session_state[chave]["selection"]["rows"]
    _definir_foco(code, cotrechos[linhas[0]] if linhas else None, origem_tabela=True)


def _mapa(code, detail, streams, territory) -> None:
    foco_key, _ = _foco(code)
    focus_error_key = f"focus_error_{code}"
    with st.form(key=f"focus_form_{code}", border=False):
        campo, botao = st.columns([2, 1], vertical_alignment="bottom")
        focus_input = campo.text_input(
            "Aproximar um trecho pelo código",
            placeholder="Código da coluna ‘Código do trecho’",
            key=f"focus_input_{code}",
        )
        focus_submitted = botao.form_submit_button("Aproximar trecho", width="stretch")
    cotrechos = detail["cotrecho"].astype(str)
    if focus_submitted:
        candidate = focus_input.strip()
        if cotrechos.eq(candidate).any():
            _definir_foco(code, candidate)
        else:
            _definir_foco(code, None)
            st.session_state[focus_error_key] = (
                "Não encontrei esse trecho nesta TI. Confira o código na tabela de trechos abaixo."
                if candidate else "Informe um código de trecho para aproximar."
            )
    if st.session_state.get(focus_error_key):
        st.warning(st.session_state[focus_error_key])

    focus_value = st.session_state.get(foco_key)
    focused_detail = detail.loc[cotrechos.eq(focus_value)]
    if not focused_detail.empty:
        st.caption(f"Foco no trecho {focus_value}, destacado em laranja.")
        st.button("Voltar ao enquadramento da TI", key=f"clear_focus_{code}",
                  on_click=_definir_foco, args=(code, None), icon=":material/zoom_out_map:")

    if territory.empty:
        estado("indisponivel", "O limite da TI não foi encontrado na camada Silver territorial.")
        return

    layers = [
        camada_limite_ti(_outlines(territory)),
        pdk.Layer(
            "PathLayer",
            id="trechos",
            data=streams,
            get_path="path",
            get_color=COR_DRENAGEM,
            width_scale=1,
            width_min_pixels=2,
            get_width=2,
            pickable=True,
            auto_highlight=True,
        ),
    ]
    items = [(tokens.LIMITE_TI, "Limite da TI"), (COR_DRENAGEM, "Drenagem mapeada (BHO6)")]
    view_state = enquadrar(territory.total_bounds)
    if not focused_detail.empty:
        view_state = enquadrar(focused_detail.total_bounds)
        items.append((COR_FOCO, "Trecho em foco"))
        layers.append(pdk.Layer(
            "PathLayer",
            id="foco",
            data=_lines(focused_detail),
            get_path="path",
            get_color=COR_FOCO,
            width_scale=2,
            width_min_pixels=tokens.ESPESSURA_SELECIONADA,
            get_width=tokens.ESPESSURA_SELECIONADA,
            pickable=True,
            auto_highlight=True,
        ))
    chave = f"mapa_trechos_{code}_{focus_value or ''}"
    st.pydeck_chart(CompactDeck(
        layers=layers,
        initial_view_state=view_state,
        tooltip=dica("{nome}\nExtensão: {comprimento_km} km\nOrdem de Strahler: {ordem_strahler}\nTrecho: {cotrecho}"),
        map_style=ESTILO_BASE,
    ), width="stretch", height=tokens.ALTURA_MAPA, key=chave,
        on_select=partial(_clicar_no_mapa, code, chave), selection_mode="single-object")
    legenda(items, linhas=("Limite da TI", "Drenagem mapeada (BHO6)", "Trecho em foco"))
    if not focused_detail.empty:
        _atributos(focused_detail)


def _atributos(focused: gpd.GeoDataFrame) -> None:
    """Todos os atributos do trecho em foco, como publicados na Gold."""
    titulo_componente("Atributos do trecho selecionado")
    linha = preparar(focused.head(1), [c for c in focused.columns if c not in ("geometry", "codigo_ti")])
    itens = []
    for nome, valor in linha.iloc[0].items():
        if pd.isna(valor):
            texto = "Sem informação"
        elif nome == ROTULOS["comprimento_km"]:
            texto = formatar(valor, 3, " km")
        elif isinstance(valor, float) and valor.is_integer():
            texto = str(int(valor))  # inteiros com ausentes chegam como decimais
        else:
            texto = str(valor)
        itens.append((nome, texto))
    ficha(itens)


def _nomenclaturas(code, names, selected) -> None:
    with st.expander(f"Nomes registrados ({int(selected['qtd_nomes_distintos'])} distintos)"):
        if names.empty:
            st.write("Nenhum nome hidrográfico disponível para os trechos encontrados.")
        else:
            columns = ["nome_hidrografico", "qtd_trechos", "extensao_km"]
            shown = names.sort_values(["extensao_km", "qtd_trechos"], ascending=False)
            tabela(estilizar(shown, columns, {"qtd_trechos": 0, "extensao_km": 2}))
            baixar_csv(
                "Baixar nomes desta TI (CSV)", preparar(shown, columns),
                f"nomenclaturas_ti_{code}.csv", "download_names",
            )
        st.caption("Nomes iguais não garantem rios únicos.")


SEM_NOME = "Sem nome na fonte"


def consultar_trechos(detail: pd.DataFrame, nome: str | None, ordens: list) -> pd.DataFrame:
    """Recorte por nome e ordem; critério vazio não filtra."""
    mascara = pd.Series(True, index=detail.index)
    if nome is not None:
        mascara &= detail["nome_hidrografico"].fillna(SEM_NOME).eq(nome)
    if ordens:
        mascara &= detail["nustrahler"].isin(ordens)
    return detail.loc[mascara]


def _trechos(code, detail) -> None:
    # Interruptor, e não expander: a tabela e o CSV só são montados quando pedidos.
    if not st.toggle("Mostrar tabela e exportação dos trechos", key=filtro("trechos", False)):
        return
    if detail.empty:
        st.write("Não há trechos lineares mapeados para esta TI.")
        return

    nomes = sorted(detail["nome_hidrografico"].fillna(SEM_NOME).unique())
    ordens_disponiveis = sorted(int(v) for v in detail["nustrahler"].dropna().unique())
    por_nome, por_ordem = st.columns(2)
    chave_nome, chave_ordens = f"trechos_nome_{code}", f"trechos_ordens_{code}"
    nome = por_nome.selectbox("Nome na fonte", nomes, index=None, placeholder="Todos",
                              key=filtro(chave_nome, None, nomes))
    ordens = por_ordem.multiselect("Ordem de Strahler", ordens_disponiveis, placeholder="Todas",
                                   key=filtro(chave_ordens, [], ordens_disponiveis, multiplo=True))
    consulta = consultar_trechos(detail, nome, ordens)
    botao_limpar(chave_nome, chave_ordens, chave=f"limpar_trechos_{code}")
    st.caption(
        f"{formatar(len(consulta), 0)} de {formatar(len(detail), 0)} registros. Marque uma linha para "
        "aproximar o trecho no mapa acima."
    )
    if consulta.empty:
        estado("sem_resultado", "Nenhum trecho atende à consulta. Limpe os filtros para ver todos.")
        return

    columns = [c for c in consulta.columns if c not in ("geometry", "codigo_ti")]
    trechos = preparar(consulta, columns)
    _, geracao = _foco(code)
    chave = f"tabela_trechos_{code}_{st.session_state.get(geracao, 0)}_{nome}_{ordens}"
    # Sem Styler: TIs grandes ultrapassariam o limite de células estilizadas.
    tabela(
        trechos, key=chave, selection_mode="single-row", height=320,
        on_select=partial(_selecionar_na_tabela, code, chave, consulta["cotrecho"].astype(str).tolist()),
        column_config={ROTULOS["comprimento_km"]: st.column_config.NumberColumn(format="localized")},
    )
    baixar_csv(
        f"Baixar trechos da consulta (CSV, {formatar(len(trechos), 0)} registros)", trechos,
        f"trechos_hidrograficos_ti_{code}.csv", "download_details",
    )
    metadados(fonte=FONTE, territorio=f"TI {code}", metodo=METODO)


# rótulo -> (coluna, casas decimais)
MEDIDAS_COMPARACAO = {
    "Extensão mapeada (km)": ("extensao_km", 1),
    "Trechos": ("qtd_trechos", 0),
    "Densidade (km/km²)": ("densidade_km_por_km2", 3),
    "Extensão nomeada (%)": ("percentual_extensao_nomeada", 1),
}


def _grafico_comparacao(comparison: pd.DataFrame) -> None:
    opcoes = list(MEDIDAS_COMPARACAO)
    medida = st.radio("Indicador do gráfico", opcoes, horizontal=True,
                      key=filtro("comparacao_medida_drenagem", opcoes[0], opcoes))
    coluna, casas = MEDIDAS_COMPARACAO[medida]
    # Há TIs homônimas: o código no eixo impede que suas barras sejam empilhadas.
    rotulado = comparison.assign(rotulo=comparison["codigo_ti"] + " · " + comparison["nome_ti"])
    sem_valor = rotulado.loc[rotulado[coluna].isna(), "rotulo"]
    com_valor = rotulado.dropna(subset=[coluna])
    if not com_valor.empty:
        grafico_barras(com_valor, "rotulo", coluna, medida, casas=casas, rotular=True)
    if not sem_valor.empty:
        st.caption("Não se aplica (sem trecho mapeado, fora do gráfico): " + ", ".join(sem_valor) + ".")
    if coluna == "percentual_extensao_nomeada":
        st.caption(
            "Percentuais sobre bases pequenas variam muito: leia junto com a extensão. Extensão "
            "mapeada em km: " + "; ".join(
                f"{r.rotulo}: {formatar(r.extensao_km, 1)}" for r in rotulado.itertuples()) + "."
        )


def render_comparacao(comparison: pd.DataFrame) -> None:
    comparison = comparison.sort_values("extensao_km", ascending=False)
    columns = [
        "nome_ti", "codigo_ti", "ufs", "qtd_trechos", "extensao_km",
        "percentual_extensao_nomeada", "densidade_km_por_km2", "status_hidrografia",
    ]
    casas = {
        "qtd_trechos": 0, "extensao_km": 1,
        "percentual_extensao_nomeada": 1, "densidade_km_por_km2": 3,
    }
    if len(comparison) > 1:
        _grafico_comparacao(comparison)
    tabela(estilizar(comparison, columns, casas))
    baixar_csv(
        "Baixar comparação de drenagem (CSV)", preparar(comparison, columns),
        "comparacao_hidrografia_tis.csv", "download_comparison",
    )
    st.caption("As medidas são calculadas dentro de cada TI. Extensões entre territórios podem repetir trechos compartilhados.")


def render_qualidade(quality: dict) -> None:
    cabecalho_secao("Drenagem: cobertura e limitações da BHO6")
    total = int(quality["rows"])
    named = total - int(quality["missing_names"])
    grupo_indicadores([
        Indicador("Trechos na BHO6", formatar(total, 0)),
        Indicador("Com nome", formatar(named, 0)),
        Indicador("Sem nome", formatar(quality["missing_names"], 0)),
        Indicador("Completude nominal", f"{formatar(named / total * 100)}%" if total else "—"),
    ])
    metadados(fonte="ANA BHO6, relatório de qualidade da Silver", metodo=METODO)
    st.caption(
        "A Silver prioriza o nome principal da fonte e usa o nome original como alternativa. Valores vazios, "
        "espaços e o texto 'NULL' são tratados como ausentes; por isso a contagem pode diferir da fonte bruta."
    )
    st.progress(named / total if total else 0, text="Proporção de trechos com nome disponível")
    st.write(
        f"A camada contém {formatar(quality['coastline_rows'], 0)} feições classificadas como linha de costa. "
        "Elas permanecem na Silver e são excluídas dos indicadores territoriais de drenagem."
    )
    warnings = quality.get("warnings", [])
    if warnings:
        with st.expander("Ressalvas registradas na ingestão"):
            for warning in warnings:
                st.write(f"- {warning}")
    st.info(
        "A ausência de nome ou de trecho mapeado representa uma lacuna de informação da fonte. "
        "Não comprova ausência de rios ou de água no território."
    )
