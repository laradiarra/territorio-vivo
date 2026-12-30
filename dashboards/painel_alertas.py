"""Painel de alertas de desmatamento (PoC 005).

Apenas apresenta a Gold: nenhuma área, contagem ou percentual é recalculado aqui.
"""

from __future__ import annotations

from functools import partial
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from design_system.charts import cor_zona, eixo_numerico
from design_system.maps import feicao_selecionada
from design_system.components import (
    Indicador,
    cabecalho_secao,
    estado,
    ficha,
    fundamentacao,
    grupo_indicadores,
    mapa_e_leitura,
    metadados,
    nota_metodologica,
    tabela,
    titulo_componente,
)
from contexto import botao_limpar, filtro, visao
from design_system import tokens
from mapa_alertas import render_mapa
from recorte_alertas import mascara, recalcular
from territorio_vivo.alertas_desmatamento.contrato import (
    GOLD_FILES, GOLD_REPORT, INDICADORES_FILE, INTERSECOES_FILE, SERIE_FILE, VETORES,
    VETORES_FILE, ZONAS, ZONAS_FILE,
)
from ui_comum import (
    NOMES_ZONA, ROTULOS, aviso_entorno, avisos_de_consistencia, baixar_csv, estilizar, formatar,
    link_documento, listar_analises, preparar, versao,
)

COMANDO = "python -m territorio_vivo.alertas_desmatamento"
FONTE = "MapBiomas Alerta"
METODO = "docs/poc-005-alertas.md"

# (coluna, casas decimais) das comparações entre as zonas.
ABSOLUTOS = [
    ("quantidade_alertas", 0), ("area_somada_ha", 2), ("area_sem_sobreposicao_ha", 2),
    ("diferenca_sobreposicao_ha", 4), ("area_media_ha", 2), ("area_mediana_ha", 2),
    ("maior_intersecao_ha", 2),
]
PROPORCIONAIS = [
    ("area_zona_ha", 0), ("percentual_area_com_alertas", 3), ("alertas_por_100_km2", 2),
    ("dias_publicacao_media", 0), ("dias_publicacao_mediana", 0), ("dias_publicacao_min", 0),
    ("dias_publicacao_max", 0),
]
COLUNAS_ALERTAS = [
    "codigo_ti", "nome_ti", "zona", "codigo_alerta", "ano_deteccao", "data_deteccao",
    "data_imagem_anterior", "data_imagem_posterior", "data_publicacao", "dias_ate_publicacao",
    "vetor_pressao", "fontes_deteccao", "municipio", "estado", "area_informada_ha",
    "area_alerta_ha", "area_intersectada_ha",
]

# Ficam ao lado dos indicadores que qualificam.
AVISOS_ESSENCIAIS = (
    "A data de detecção não é necessariamente a data em que o desmatamento ocorreu.",
    "Ausência de alerta registrado não comprova ausência de desmatamento.",
    "O vetor de pressão é a classificação da fonte, não prova independente de causa; "
    "um alerta, sozinho, não comprova ilegalidade.",
    "Anos recentes podem estar incompletos por atraso de publicação: uma queda não "
    "indica, por si só, redução do desmatamento.",
)
AVISO_INTERVALO = "O intervalo até a publicação não mede apenas o tempo de processamento da equipe."
AVISO_COMPARABILIDADE = (
    "Estes valores não são diretamente comparáveis aos de uso e cobertura da terra "
    "(outra fonte, outro método)."
)


@st.cache_data(show_spinner="Lendo alertas...", max_entries=12)
def carregar_tabela(caminho: str, versao_arquivo: int) -> pd.DataFrame:
    return pd.read_parquet(caminho)


def _ler(analise: dict, nome: str) -> pd.DataFrame:
    caminho = analise["pasta"] / nome
    return carregar_tabela(str(caminho), versao(caminho))


def nome_vetor(codigo: str) -> str:
    return VETORES.get(codigo, codigo)


def _identificacao(analise: dict) -> None:
    versao_fonte = analise.get("versao_fonte")
    ficha([
        ("Código da TI", analise["codigo_ti"]),
        ("Período de detecção", f"{analise['ano_inicial']}–{analise['ano_final']}"),
        ("Entorno (buffer)", formatar(analise["buffer_m"] / 1000, 1, " km")),
        ("Exportação da fonte",
         pd.Timestamp(versao_fonte).strftime("%d/%m/%Y") if versao_fonte else "Não identificada"),
    ])
    if versao_fonte and analise["ano_final"] >= int(versao_fonte[:4]):
        st.warning("O último ano do período é o da exportação da fonte e está incompleto.")


def _principais(analise: dict, indicadores: pd.DataFrame) -> None:
    grupo_indicadores([
        Indicador("Alertas distintos", formatar(analise["alertas_distintos"], 0)),
        Indicador("Interseções com as zonas", formatar(analise["intersecoes"], 0)),
        Indicador("Alertas nas duas zonas", formatar(analise["alertas_nas_duas_zonas"], 0),
                  ajuda="Um alerta que cruza o limite conta uma vez em cada zona, com a parte "
                        "da área que cabe a ela."),
    ])
    linhas = indicadores.set_index("zona")
    with st.container(horizontal=True, gap="medium"):
        for zona in ZONAS:
            linha = linhas.loc[zona]
            with st.container(width=tokens.LARGURA_GRUPO_ZONA, border=True):
                grupo_indicadores([
                    Indicador("Alertas", formatar(linha["quantidade_alertas"], 0)),
                    Indicador("Área (ha)", formatar(linha["area_sem_sobreposicao_ha"], 2),
                              "Sem sobreposição"),
                    Indicador("Área com alertas",
                              formatar(linha["percentual_area_com_alertas"], 3, "%"), "Parcela da zona"),
                ], titulo=NOMES_ZONA[zona], largura=tokens.LARGURA_INDICADOR_COMPACTO)


def _leitura(analise: dict, indicadores: pd.DataFrame) -> None:
    """Ao lado do mapa: ressalvas essenciais e comparação proporcional ao tamanho das zonas."""
    sobreposicao = analise.get("sobreposicao_entorno")
    entorno = aviso_entorno(sobreposicao)
    if sobreposicao and sobreposicao["territorios"]:
        entorno += (
            f" {formatar(sobreposicao['intersecoes'], 0)} interseções do entorno tocam essas "
            f"terras ({formatar(sobreposicao['area_intersecoes_ha'], 1, ' ha')} dentro delas)."
        )
    nota_metodologica((entorno, *AVISOS_ESSENCIAIS))


# medida -> (coluna, casas decimais) dos dois gráficos ao lado do mapa.
MEDIDAS = {
    "Absolutas": (("quantidade_alertas", 0), ("area_sem_sobreposicao_ha", 2)),
    "Proporcionais": (("percentual_area_com_alertas", 3), ("alertas_por_100_km2", 2)),
}


def _medidas_do_recorte(indicadores: pd.DataFrame) -> None:
    titulo_componente("Recorte por zona")
    opcoes = list(MEDIDAS)
    medida = st.radio("Medidas", opcoes, horizontal=True,
                      key=filtro("alertas_medidas", "Proporcionais", opcoes))
    for coluna, casas in MEDIDAS[medida]:
        _barras_zona(indicadores, coluna, casas)


def descrever_recorte(anos: list[int], zonas: list[str]) -> str:
    return (f"detecção em {', '.join(map(str, sorted(anos)))} · "
            + " e ".join(NOMES_ZONA[z] for z in ZONAS if z in zonas))


def comparacao(indicadores: pd.DataFrame, metricas: list[tuple[str, int]]) -> pd.DataFrame:
    """Indicador nas linhas, zona nas colunas, já formatado."""
    linhas = indicadores.set_index("zona")
    return pd.DataFrame(
        {
            NOMES_ZONA[z]: [formatar(linhas.at[z, c], casas) for c, casas in metricas]
            for z in ZONAS if z in linhas.index
        },
        index=pd.Index([ROTULOS[c] for c, _ in metricas], name="Indicador"),
    )


def _barras_zona(indicadores: pd.DataFrame, coluna: str, casas: int) -> None:
    dados = pd.DataFrame({
        "zona": indicadores["zona"].map(NOMES_ZONA),
        "valor": indicadores[coluna],
        "texto": indicadores[coluna].map(lambda v: formatar(v, casas)),
    })
    st.altair_chart(
        alt.Chart(dados).mark_bar(cornerRadiusEnd=4).encode(
            x=alt.X("valor:Q", title=ROTULOS[coluna], axis=eixo_numerico()),
            y=alt.Y("zona:N", title=None, sort=list(NOMES_ZONA.values())),
            color=cor_zona().legend(None),
            tooltip=[alt.Tooltip("zona:N", title="Zona"), alt.Tooltip("texto:N", title=ROTULOS[coluna])],
        ),
        width="stretch",
    )


def _comparacao(indicadores: pd.DataFrame) -> None:
    absoluta, proporcional = st.columns(2)
    with absoluta:
        titulo_componente("Comparação absoluta")
        _barras_zona(indicadores, "area_sem_sobreposicao_ha", 2)
        tabela(comparacao(indicadores, ABSOLUTOS), hide_index=False)
    with proporcional:
        titulo_componente("Comparação proporcional e publicação")
        tabela(comparacao(indicadores, PROPORCIONAIS), hide_index=False)
        st.caption(AVISO_INTERVALO)


def _serie(serie: pd.DataFrame) -> None:
    graficos = st.columns(2)
    for destino, (coluna, casas) in zip(
        graficos, (("quantidade_alertas", 0), ("area_sem_sobreposicao_ha", 2))
    ):
        dados = pd.DataFrame({
            "ano": serie["ano"].astype(str),
            "zona": serie["zona"].map(NOMES_ZONA),
            "valor": serie[coluna],
            "texto": serie[coluna].map(lambda v: formatar(v, casas)),
        })
        destino.altair_chart(
            alt.Chart(dados).mark_bar().encode(
                x=alt.X("ano:O", title="Ano de detecção", axis=alt.Axis(labelAngle=0)),
                xOffset=alt.XOffset("zona:N", sort=list(NOMES_ZONA.values())),
                y=alt.Y("valor:Q", title=ROTULOS[coluna], axis=eixo_numerico()),
                color=cor_zona(),
                tooltip=[alt.Tooltip("ano:O", title="Ano"), alt.Tooltip("zona:N", title="Zona"),
                         alt.Tooltip("texto:N", title=ROTULOS[coluna])],
            ),
            width="stretch",
        )
    st.caption("A área é unida dentro de cada ano: a soma dos anos pode superar a área do período.")
    with st.expander("Consultar a série em tabela"):
        colunas = ["zona", "ano", "quantidade_alertas", "area_somada_ha", "area_sem_sobreposicao_ha"]
        anual = serie.assign(zona=serie["zona"].map(NOMES_ZONA), ano=serie["ano"].astype(str))
        tabela(estilizar(anual, colunas, {"area_somada_ha": 2, "area_sem_sobreposicao_ha": 2}))


def _vetores(vetores: pd.DataFrame) -> None:
    titulo_componente("Vetor de pressão informado pela fonte")
    if vetores.empty:
        st.write("Nenhum alerta registrado no período.")
        return
    nomeados = _com_nomes(vetores)
    dados = nomeados.assign(texto=nomeados["quantidade_alertas"].map(lambda v: formatar(v, 0)))
    st.altair_chart(
        alt.Chart(dados[["zona", "vetor_pressao", "quantidade_alertas", "texto"]]).mark_bar().encode(
            x=alt.X("quantidade_alertas:Q", title="Alertas", axis=eixo_numerico()),
            y=alt.Y("vetor_pressao:N", title=None, sort="-x", axis=alt.Axis(labelLimit=420)),
            yOffset=alt.YOffset("zona:N", sort=list(NOMES_ZONA.values())),
            color=cor_zona(),
            tooltip=[alt.Tooltip("zona:N", title="Zona"), alt.Tooltip("vetor_pressao:N", title="Vetor"),
                     alt.Tooltip("texto:N", title="Alertas")],
        ).properties(height=alt.Step(18)),
        width="stretch",
    )
    colunas = ["zona", "vetor_pressao", "quantidade_alertas", "percentual_alertas_zona",
               "area_sem_sobreposicao_ha"]
    tabela(estilizar(nomeados, colunas, {"percentual_alertas_zona": 1, "area_sem_sobreposicao_ha": 2}))


def tabela_alertas(intersecoes: pd.DataFrame) -> pd.DataFrame:
    """Detalhamento sem geometria, com rótulos, para exportação."""
    saida = _com_nomes(intersecoes)
    datas = [c for c in COLUNAS_ALERTAS if c.startswith("data_")]
    saida[datas] = saida[datas].apply(lambda s: s.dt.strftime("%Y-%m-%d"))
    return preparar(saida, COLUNAS_ALERTAS)


def _com_nomes(tabela: pd.DataFrame) -> pd.DataFrame:
    """Códigos de zona e vetor trocados pelos rótulos exibidos."""
    saida = tabela.assign(zona=tabela["zona"].map(NOMES_ZONA))
    if "vetor_pressao" in saida:
        saida["vetor_pressao"] = saida["vetor_pressao"].map(nome_vetor)
    return saida


def _chaves_selecao(chave: str) -> tuple[str, str]:
    return f"alerta_sel_{chave}", f"gen_alertas_{chave}"


def _definir_alerta(chave: str, alerta: tuple[int, str] | None, *, origem_tabela: bool = False) -> None:
    selecao, geracao = _chaves_selecao(chave)
    if alerta is None:
        st.session_state.pop(selecao, None)
    else:
        st.session_state[selecao] = alerta
    if not origem_tabela:
        # A marcação da tabela não pode apontar para um alerta diferente do mapa.
        st.session_state[geracao] = st.session_state.get(geracao, 0) + 1


def _clicar_no_mapa(chave: str, chave_mapa: str) -> None:
    feicao = feicao_selecionada(st.session_state.get(chave_mapa), "alertas")
    if feicao:
        _definir_alerta(chave, (int(feicao["codigo"]), feicao["zona_id"]))


def _selecionar_na_tabela(chave: str, chave_tabela: str, alertas: list[tuple[int, str]]) -> None:
    linhas = st.session_state[chave_tabela]["selection"]["rows"]
    _definir_alerta(chave, alertas[linhas[0]] if linhas else None, origem_tabela=True)


def _atributos(detalhe: pd.DataFrame, chave: str, alerta: tuple[int, str]) -> None:
    codigo, zona = alerta
    do_alerta = detalhe[detalhe["codigo_alerta"].eq(codigo)]
    linha = tabela_alertas(do_alerta[do_alerta["zona"].eq(zona)]).iloc[0]
    titulo_componente(f"Alerta {codigo} · {NOMES_ZONA[zona]}")
    itens = []
    for nome, valor in linha.items():
        if pd.isna(valor):
            texto = "Sem dado"
        elif isinstance(valor, float):
            texto = formatar(valor, 2)
        else:
            texto = nome_vetor(str(valor))
        itens.append((nome, texto))
    ficha(itens)
    for outra in do_alerta[do_alerta["zona"].ne(zona)].itertuples():
        st.caption(
            f"Este alerta atravessa o limite: também tem {formatar(outra.area_intersectada_ha, 2, ' ha')} "
            f"em {NOMES_ZONA[outra.zona]}. Na contagem de alertas distintos ele vale um."
        )
    st.button("Limpar seleção do alerta", key="limpar_alerta", on_click=_definir_alerta,
              args=(chave, None), icon=":material/zoom_out_map:")


def _registros(analise: dict, chave: str, recorte: pd.DataFrame, indicadores: pd.DataFrame,
               descricao: str) -> None:
    cabecalho_secao("Registros do recorte")
    if recorte.empty:
        st.write("Nenhum registro no recorte.")
        return
    st.caption(
        f"{formatar(len(recorte), 0)} registros (um por alerta e zona), "
        f"{formatar(recorte['codigo_alerta'].nunique(), 0)} alertas distintos. Marque uma linha para "
        "ver os atributos e aproximar o mapa."
    )
    exibidos = tabela_alertas(recorte)
    _, geracao = _chaves_selecao(chave)
    assinatura = hash(tuple(zip(recorte["codigo_alerta"], recorte["zona"])))
    chave_tabela = f"tabela_alertas_{chave}_{st.session_state.get(geracao, 0)}_{assinatura}"
    ids = [(int(c), z) for c, z in zip(recorte["codigo_alerta"], recorte["zona"])]
    tabela(exibidos, key=chave_tabela, selection_mode="single-row", height=320,
           on_select=partial(_selecionar_na_tabela, chave, chave_tabela, ids))
    with st.container(horizontal=True):
        sufixo = f"recorte_{analise['pasta'].name}.csv"
        baixar_csv(f"Registros do recorte (CSV, {formatar(len(exibidos), 0)})", exibidos,
                   f"alertas_{sufixo}", "download_alertas_recorte")
        resumo = _com_nomes(indicadores).assign(recorte=descricao)
        baixar_csv("Indicadores do recorte (CSV)", preparar(resumo, list(resumo.columns)),
                   f"indicadores_{sufixo}", "download_alertas_recorte_indicadores")
    metadados(fonte=FONTE, recorte=descricao,
              territorio=f"{analise['nome_ti']} ({analise['codigo_ti']}) e entorno", metodo=METODO)


def _exportar(analise: dict, detalhe, indicadores, serie, vetores) -> None:
    with st.expander("Exportação do período completo"):
        sufixo = f"{analise['pasta'].name}.csv"
        st.caption("Sem os filtros do recorte: indicadores, série anual, vetores e um registro por alerta e zona.")
        botoes = st.container(horizontal=True)
        for rotulo, dados, nome in (
            ("Indicadores por zona", preparar(_com_nomes(indicadores), list(indicadores.columns)),
             "indicadores"),
            ("Série anual", preparar(_com_nomes(serie), list(serie.columns)), "serie_anual"),
            ("Vetores de pressão", preparar(_com_nomes(vetores), list(vetores.columns)), "vetores"),
            ("Alertas por zona", tabela_alertas(detalhe), "alertas"),
        ):
            with botoes:
                baixar_csv(f"{rotulo} (CSV)", dados, f"{nome}_{sufixo}", f"download_alertas_{nome}")


@st.cache_data(show_spinner=False, max_entries=4)
def carregar_detalhe(caminho: str, versao_arquivo: int) -> pd.DataFrame:
    return pd.read_parquet(caminho, columns=COLUNAS_ALERTAS)


def render(gold: Path, territorios: Path) -> None:
    analises, problemas = listar_analises(
        gold, GOLD_REPORT, GOLD_FILES, {"indicadores", "alertas_distintos"}
    )
    for problema in problemas:
        estado("indisponivel", f"Não consegui usar uma análise de alertas ({problema}). Reexecute `{COMANDO}`.")
    if not analises:
        estado("nao_processado", f"Os dados de alertas de desmatamento ainda não foram gerados. Execute `{COMANDO}`.")
        return

    coluna, _ = st.columns([2, 1])
    escolha = coluna.selectbox("Análise disponível", list(analises),
                               key=filtro("alertas_analise", next(iter(analises)), list(analises)))
    analise = analises[escolha]
    try:
        indicadores = _ler(analise, INDICADORES_FILE)
        serie = _ler(analise, SERIE_FILE)
        vetores = _ler(analise, VETORES_FILE)
        _identificacao(analise)
        for aviso in avisos_de_consistencia(analise["pasta"], analise, territorios):
            estado("inconsistente", aviso)
        caminho = analise["pasta"] / INTERSECOES_FILE
        detalhe = carregar_detalhe(str(caminho), versao(caminho))

        cabecalho_secao(
            "Período completo",
            f"{analise['ano_inicial']}–{analise['ano_final']}, interior e entorno. "
            "Não muda com os filtros abaixo.",
        )
        _principais(analise, indicadores)

        cabecalho_secao(
            "Explorar um recorte",
            "Ano e zona afetam os indicadores desta seção, o mapa, os gráficos, os registros e a "
            "exportação do recorte.",
        )
        anos = list(range(analise["ano_inicial"], analise["ano_final"] + 1))
        # A chave inclui a análise: os anos de uma não valem para outra.
        nomes = (f"alertas_anos_{escolha}", f"alertas_zonas_{escolha}")
        por_ano, por_zona = st.columns([3, 2])
        anos_visiveis = por_ano.multiselect(
            "Anos de detecção", anos, placeholder="Selecione", key=filtro(nomes[0], anos, anos, multiplo=True))
        zonas_visiveis = por_zona.multiselect(
            "Zonas", list(ZONAS), format_func=NOMES_ZONA.get, placeholder="Selecione",
            key=filtro(nomes[1], list(ZONAS), list(ZONAS), multiplo=True))
        botao_limpar(*nomes, chave="limpar_alertas")

        recorte = detalhe[mascara(detalhe, anos_visiveis, zonas_visiveis)]
        selecao_key, _ = _chaves_selecao(escolha)
        selecionado = st.session_state.get(selecao_key)
        if selecionado and not (recorte["codigo_alerta"].eq(selecionado[0])
                                & recorte["zona"].eq(selecionado[1])).any():
            _definir_alerta(escolha, None)  # o filtro tirou o alerta do recorte
            selecionado = None

        completo = len(anos_visiveis) == len(anos) and len(zonas_visiveis) == len(ZONAS)
        sem_criterio = not anos_visiveis or not zonas_visiveis
        ind_recorte, vet_recorte = indicadores, vetores
        if not completo:
            areas = tuple((str(z), float(a)) for z, a in zip(indicadores["zona"], indicadores["area_zona_ha"]))
            ind_recorte, vet_recorte = recalcular(
                str(caminho), versao(caminho), tuple(anos_visiveis), tuple(zonas_visiveis), areas)
        serie_recorte = serie[serie["ano"].isin(anos_visiveis) & serie["zona"].isin(zonas_visiveis)]
        descricao = descrever_recorte(anos_visiveis, zonas_visiveis)

        if sem_criterio:
            estado("sem_resultado", "Selecione ao menos um ano e uma zona para ver o recorte.")
        else:
            grupo_indicadores([
                Indicador("Alertas distintos no recorte",
                          formatar(recorte["codigo_alerta"].nunique(), 0)),
                Indicador("Interseções no recorte", formatar(len(recorte), 0)),
                Indicador("Área no recorte (ha)",
                          formatar(ind_recorte["area_sem_sobreposicao_ha"].sum(), 2),
                          "Sem sobreposição; zonas não se sobrepõem"),
            ])

        mapa, lateral = mapa_e_leitura("alertas")
        with mapa:
            render_mapa(caminho, analise["pasta"] / ZONAS_FILE, anos_visiveis, zonas_visiveis,
                        selecionado, escolha, partial(_clicar_no_mapa, escolha))
        with lateral:
            _leitura(analise, indicadores)
            if not sem_criterio:
                _medidas_do_recorte(ind_recorte)
        if selecionado:
            _atributos(detalhe, escolha, selecionado)

        if not sem_criterio:
            cabecalho_secao("Gráficos do recorte")
            escolhida = visao("alertas_visao", "Visão",
                              ["Série anual", "Interior e entorno", "Vetor de pressão"])
            if escolhida == "Série anual":
                _serie(serie_recorte)
            elif escolhida == "Interior e entorno":
                _comparacao(ind_recorte)
            else:
                _vetores(vet_recorte)
            _registros(analise, escolha, recorte, ind_recorte, descricao)

        _exportar(analise, detalhe, indicadores, serie, vetores)
        with fundamentacao():
            st.markdown(
                "Alertas publicados pelo MapBiomas Alerta, intersectados com o interior da TI e o entorno; "
                "áreas calculadas em projeção de área igual e unidas quando há sobreposição. Com filtros, "
                "o recorte é refeito pelas mesmas funções sobre as interseções publicadas. "
                f"{AVISO_COMPARABILIDADE} {AVISO_INTERVALO} Método completo em {link_documento(METODO)}."
            )
    except (OSError, ValueError, KeyError) as exc:
        estado("falha", f"Não consegui ler os produtos de alertas: {exc}")
