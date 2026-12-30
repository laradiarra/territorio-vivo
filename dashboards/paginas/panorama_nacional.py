"""Visão do projeto inteiro: territórios, cobertura das fontes e estudos piloto."""

import json
from functools import partial

import pandas as pd
import pydeck as pdk
import streamlit as st

import painel_agua
import painel_hidrografia
from contexto import (
    AGUA_GOLD_DIR, PAGINAS, TI_PATH, botao_limpar, definir, estudos_piloto, filtro, geometrias_nacionais,
    hidrografia, link, nomes_piloto, por_codigo, territorios,
)
from design_system import tokens
from design_system.components import (
    Indicador, cabecalho_pagina, cabecalho_secao, ficha, grupo_indicadores, metadados, tabela,
)
from design_system.maps import (
    ESTILO_BASE, CompactDeck, dica, enquadrar, feicao_selecionada, legenda, rgb,
)
from ui_comum import formatar, versao

TEMAS_ESTUDO = ("Uso e cobertura da terra", "Monitoramento ambiental")


@st.cache_data(show_spinner="Preparando mapa nacional...", max_entries=8)
def montar_geojson(caminho: str, versao_arquivo: int, piloto: tuple[str, ...],
                   selecionada: str | None) -> tuple[dict, list, list | None]:
    atributos = pd.read_parquet(caminho, columns=["codigo_ti", "nome_ti", "ufs"]).astype(
        {"codigo_ti": str})
    mapa = geometrias_nacionais(caminho, versao_arquivo).merge(atributos, on="codigo_ti", how="left")
    destaque = mapa["codigo_ti"].isin(piloto)
    mapa["cor"] = [rgb(tokens.SECONDARY, 235) if d else rgb(tokens.TERRITORIO, 170) for d in destaque]
    marcada = mapa["codigo_ti"].eq(selecionada)
    mapa.loc[marcada, "cor"] = pd.Series([rgb(tokens.FEICAO_SELECIONADA, 245)] * int(marcada.sum()),
                                         index=mapa.index[marcada], dtype=object)
    mapa["estudo"] = ["Com estudo piloto" if d else "Sem estudo piloto" for d in destaque]
    propriedades = ["codigo_ti", "nome_ti", "ufs", "cor", "estudo", "geometry"]
    geojson = json.loads(mapa[propriedades].to_json(drop_id=True))
    limites_ti = [float(v) for v in mapa.loc[marcada].total_bounds] if marcada.any() else None
    return geojson, [float(v) for v in mapa.total_bounds], limites_ti


def _clicar_no_mapa(chave: str) -> None:
    feicao = feicao_selecionada(st.session_state.get(chave), "territorios")
    if feicao:
        definir("panorama_ti", str(feicao["codigo_ti"]))


def mapa_nacional(estudos: dict, selecionada: str | None) -> None:
    destacar = st.toggle("Destacar terras com estudo piloto",
                         key=filtro("panorama_destaque", True))
    piloto = tuple(sorted(estudos)) if destacar else ()
    geojson, limites, limites_ti = montar_geojson(str(TI_PATH), versao(TI_PATH), piloto, selecionada)
    tamanho = (tokens.LARGURA_MAPA, tokens.ALTURA_MAPA)
    vista = (enquadrar(limites_ti, zoom_min=2, zoom_max=7, tamanho=tamanho) if limites_ti
             else enquadrar(limites, zoom_min=2, tamanho=tamanho))
    # A chave muda com a seleção: o mapa nunca guarda uma seleção antiga.
    chave = f"mapa_nacional_{selecionada or ''}"
    st.pydeck_chart(CompactDeck(
        layers=[pdk.Layer(
            "GeoJsonLayer", geojson, id="territorios", pickable=True, auto_highlight=True,
            get_fill_color="properties.cor", get_line_color=rgb(tokens.LIMITE_TI, 180),
            line_width_min_pixels=0.6,
        )],
        initial_view_state=vista,
        map_style=ESTILO_BASE,
        tooltip=dica("{nome_ti}\nCódigo: {codigo_ti} · UF: {ufs}\n{estudo}"),
    ), width="stretch", height=tokens.ALTURA_MAPA, key=chave,
        on_select=partial(_clicar_no_mapa, chave), selection_mode="single-object")
    itens = [(tokens.TERRITORIO, "Terra indígena (limites da Funai)")]
    if piloto:
        itens.append((tokens.SECONDARY, "Com estudo piloto"))
    if selecionada:
        itens.append((tokens.FEICAO_SELECIONADA, "Selecionada"))
    legenda(itens)
    st.caption("Clique em uma terra para ver o resumo, ou use a busca acima.")


def resumo_selecionada(ti: pd.Series, estudo: dict | None) -> None:
    codigo = str(ti["codigo_ti"])
    cabecalho_secao(str(ti["nome_ti"]))
    itens = [("Código da TI", codigo), ("UF(s)", str(ti["ufs"]))]
    if "area_calculada_ha" in ti:
        itens.append(("Área calculada", formatar(ti["area_calculada_ha"], 1, " ha")))
    if drenagem is not None:
        linha = drenagem.loc[drenagem["codigo_ti"].astype(str) == codigo]
        if not linha.empty:
            itens.append(("Drenagem mapeada", formatar(linha.iloc[0]["extensao_km"], 1, " km")))
    if indicadores_agua is not None:
        linha = indicadores_agua.loc[indicadores_agua["codigo_ti"].astype(str) == codigo]
        if not linha.empty:
            agua_ti = linha.iloc[0]
            itens.append(("Superfície de água em 2025",
                          formatar(agua_ti["area_agua_2025_km2"], 2, " km²")
                          if agua_ti["status_mapbiomas"] == "COM_REGISTRO" else "Sem registro MapBiomas"))
    itens.append(("Estudos piloto", ", ".join(sorted(estudo["temas"])) if estudo else "Nenhum"))
    ficha(itens)
    with st.container(horizontal=True):
        if st.button("Abrir em Territórios", type="primary", icon=":material/open_in_new:"):
            definir("ti", codigo)
            st.switch_page("paginas/territorios.py")
        botao_limpar("panorama_ti", chave="limpar_panorama", rotulo="Limpar seleção")


cabecalho_pagina("Panorama nacional", abrangencia="Cobertura nacional",
                 descricao="Terras indígenas e as fontes já processadas para cada tema.")
tis = territorios()
hidro = hidrografia()
indicadores_agua = None
drenagem = hidro[2] if hidro else None
agua = painel_agua.carregar_agua(AGUA_GOLD_DIR, hidro[0] if hidro else None)
if agua:
    painel_agua.avisar_desatualizacao(agua)
    indicadores_agua = agua["indicadores"]
estudos = estudos_piloto()


def _contagem(nome: str, valor) -> Indicador:
    # "Não processada" não cabe como valor de indicador; vai na legenda.
    if valor is None:
        return Indicador(nome, "—", "Não processada")
    return Indicador(nome, formatar(valor, 0))


total = None if tis is None else len(tis)
com_drenagem = None if drenagem is None else int(drenagem["qtd_trechos"].fillna(0).gt(0).sum())
com_agua = (None if indicadores_agua is None
            else int(indicadores_agua["status_mapbiomas"].eq("COM_REGISTRO").sum()))
grupo_indicadores([
    _contagem("Terras indígenas", total),
    _contagem("Com drenagem mapeada", com_drenagem),
    _contagem("Com registro de água", com_agua),
    _contagem("Com estudo piloto", len(estudos)),
])

selecionada = None
if tis is not None:
    rotulos = por_codigo(tis)
    codigos = list(rotulos)
    coluna, _ = st.columns([3, 2])
    selecionada = coluna.selectbox(
        "Buscar terra indígena por nome ou código", codigos, index=None, format_func=rotulos.get,
        placeholder="Digite o nome ou o código", key=filtro("panorama_ti", None, codigos),
    )

mapa, lateral = st.columns([3, 2])
with mapa:
    if tis is not None:
        mapa_nacional(estudos, selecionada)
with lateral:
    if selecionada:
        resumo_selecionada(tis.loc[tis["codigo_ti"] == selecionada].iloc[0], estudos.get(selecionada))
    cabecalho_secao("Síntese hídrica")
    sintese = []
    if drenagem is not None:
        sintese.append(painel_hidrografia.sintese(drenagem))
    if indicadores_agua is not None:
        sintese += painel_agua.sintese(indicadores_agua)
    if sintese:
        grupo_indicadores(sintese, largura=tokens.LARGURA_INDICADOR)
        st.caption("Somas das TIs; territórios sobrepostos podem repetir feições. Não medem "
                   "disponibilidade hídrica.")
    link("paginas/recursos_hidricos.py", "Analisar recursos hídricos")

    cabecalho_secao("Estudos piloto")
    if estudos:
        for codigo, estudo in sorted(estudos.items()):
            st.markdown(f"**{estudo['nome']}** ({codigo}): {', '.join(sorted(estudo['temas']))}. "
                        "Os resultados valem só para esta terra e seu entorno.")
            for tema, pagina in sorted(estudo["temas"].items()):
                link(pagina, tema)
    else:
        st.caption("Nenhuma análise de cobertura da terra ou de alertas foi publicada.")

cabecalho_secao("Cobertura das fontes")


def _abrangencia(valor) -> str:
    if valor is None:
        return "Não processada"
    return f"{formatar(valor, 0)} de {formatar(total, 0)} TIs" if total else formatar(valor, 0)


linhas = [
    ("Limites territoriais", "Funai", _abrangencia(total)),
    ("Drenagem", "ANA BHO6 (com trecho mapeado)", _abrangencia(com_drenagem)),
    ("Superfície de água", "MapBiomas Água (com registro)", _abrangencia(com_agua)),
]
for tema, fonte in zip(TEMAS_ESTUDO, ("MapBiomas cobertura e uso", "MapBiomas Alerta")):
    nomes = nomes_piloto(estudos, tema)
    linhas.append((tema, fonte, f"Somente estudo piloto: {nomes}" if nomes else "Não processada"))
tabela(pd.DataFrame(linhas, columns=["Tema", "Fonte", "Abrangência"]))
metadados(fonte="Funai, ANA e MapBiomas", metodo="Fontes e metodologia, no menu lateral")

with st.container(horizontal=True):
    for arquivo, titulo in PAGINAS["Explorar"][1:]:
        link(arquivo, titulo)
