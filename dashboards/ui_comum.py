"""Formatação, rótulos, enquadramento e legendas compartilhados pelos painéis."""

from __future__ import annotations

import hashlib
import html
import json
import math
from pathlib import Path

import altair as alt
import pandas as pd
import pydeck as pdk
import streamlit as st
from pydeck.bindings.json_tools import default_serialize

SEM_DADO = "Sem dado"
# Ajuste do zoom em relação ao vão da geometria: o objeto em foco cabe inteiro no mapa.
ZOOM_OFFSET = -0.5

# Zonas das análises de interior e entorno.
NOMES_ZONA = {"interior": "Interior da TI", "entorno": "Entorno"}
CORES_ZONA = {"interior": "#2f6b4f", "entorno": "#c98a2b"}

# Nomes de colunas das camadas -> rótulos exibidos e exportados.
ROTULOS = {
    "codigo_ti": "Código da TI",
    "nome_ti": "Terra indígena",
    "ufs": "UF(s)",
    "area_calculada_ha": "Área da TI (ha)",
    "qtd_trechos": "Trechos",
    "extensao_km": "Extensão (km)",
    "qtd_trechos_nomeados": "Trechos com nome",
    "qtd_trechos_sem_nome": "Trechos sem nome",
    "extensao_nomeada_km": "Extensão nomeada (km)",
    "extensao_sem_nome_km": "Extensão sem nome (km)",
    "percentual_trechos_nomeados": "Trechos com nome (%)",
    "percentual_extensao_nomeada": "Extensão nomeada (%)",
    "qtd_nomes_distintos": "Nomes distintos",
    "densidade_km_por_km2": "Densidade de drenagem (km/km²)",
    "status_hidrografia": "Situação da drenagem",
    "drn_pk": "ID do trecho na fonte",
    "cotrecho": "Código do trecho",
    "cocursodag": "Código do curso d'água",
    "cobacia": "Código da bacia",
    "nustrahler": "Ordem de Strahler",
    "dedominial": "Domínio",
    "dsversao": "Versão da base",
    "nome_hidrografico": "Nome na fonte",
    "comprimento_km": "Extensão dentro da TI (km)",
    "ano": "Ano",
    "area_agua_ha": "Superfície de água (ha)",
    "area_agua_km2": "Superfície de água (km²)",
    "percentual_area_com_agua": "Área da TI com água (%)",
    "media_1985_1989_ha": "Média 1985–1989 (ha)",
    "media_2021_2025_ha": "Média 2021–2025 (ha)",
    "variacao_ha": "Variação (ha)",
    "variacao_pct": "Variação (%)",
    "area_agua_2025_km2": "Superfície em 2025 (km²)",
    "pct_area_com_agua_2025": "Área da TI com água em 2025 (%)",
    "status_mapbiomas": "Registro MapBiomas",
    "colecao": "Coleção",
    "ano_inicial": "Ano inicial",
    "ano_final": "Ano final",
    "buffer_m": "Entorno (m)",
    "zona": "Zona",
    "nome_classe": "Classe",
    "nome_origem": "Classe de origem",
    "nome_destino": "Classe de destino",
    "area_ha": "Área (ha)",
    "percentual_zona_mapeada": "Parcela da zona (%)",
    "status_observacao": "Situação da observação",
    "area_rasterizada_ha": "Área rasterizada (ha)",
    "area_analisada_ha": "Área analisada (ha)",
    "area_sem_dados_ha": "Área sem dados (ha)",
    "area_alterada_ha": "Área alterada (ha)",
    "area_classe_mantida_ha": "Área com classe mantida (ha)",
    "percentual_area_alterada": "Área com classe alterada (%)",
    "codigo_alerta": "Código do alerta",
    "ano_deteccao": "Ano de detecção",
    "data_deteccao": "Data de detecção",
    "data_imagem_anterior": "Imagem anterior",
    "data_imagem_posterior": "Imagem posterior",
    "data_publicacao": "Data de publicação",
    "vetor_pressao": "Vetor de pressão (fonte)",
    "fontes_deteccao": "Sistemas de detecção",
    "bioma": "Bioma",
    "estado": "Estado",
    "municipio": "Município",
    "area_informada_ha": "Área informada pela fonte (ha)",
    "area_alerta_ha": "Área calculada do alerta (ha)",
    "area_intersectada_ha": "Área intersectada (ha)",
    "dias_ate_publicacao": "Dias até a publicação",
    "area_zona_ha": "Área da zona (ha)",
    "quantidade_alertas": "Alertas distintos",
    "quantidade_intersecoes": "Interseções",
    "area_somada_ha": "Área somada (ha)",
    "area_sem_sobreposicao_ha": "Área sem sobreposição (ha)",
    "diferenca_sobreposicao_ha": "Diferença por sobreposição (ha)",
    "area_media_ha": "Área média (ha)",
    "area_mediana_ha": "Área mediana (ha)",
    "maior_intersecao_ha": "Maior interseção (ha)",
    "percentual_area_com_alertas": "Área da zona com alertas (%)",
    "alertas_por_100_km2": "Alertas por 100 km²",
    "percentual_alertas_zona": "Parcela dos alertas da zona (%)",
    "dias_publicacao_media": "Dias até a publicação (média)",
    "dias_publicacao_mediana": "Dias até a publicação (mediana)",
    "dias_publicacao_min": "Dias até a publicação (mínimo)",
    "dias_publicacao_max": "Dias até a publicação (máximo)",
}

SITUACOES = {
    "COM_DRENAGEM_MAPEADA": "Com drenagem mapeada",
    "SEM_DRENAGEM_MAPEADA": "Sem drenagem mapeada",
    "COM_REGISTRO": "Com registro",
    "SEM_REGISTRO": "Sem registro",
    "OBSERVADA": "Observada",
    "AUSENTE_NA_ZONA": "Ausente na zona",
    "SEM_DADOS": "Sem dados",
}


# `versao` (data de modificação) invalida o cache quando um pipeline republica os arquivos.
def versao(path: Path) -> int:
    return path.stat().st_mtime_ns


def formatar(valor, casas: int = 1, unidade: str = "", ausente: str = SEM_DADO) -> str:
    """Número no padrão brasileiro. Ausência nunca é exibida como zero."""
    if pd.isna(valor) or not math.isfinite(float(valor)):
        return ausente
    numero = f"{float(valor):,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{numero}{unidade}"


def preparar(tabela: pd.DataFrame, colunas: list[str]) -> pd.DataFrame:
    """Seleciona colunas, traduz valores de situação e aplica rótulos (exibição e CSV)."""
    saida = tabela[colunas].copy()
    for coluna in ("status_hidrografia", "status_mapbiomas", "status_observacao"):
        if coluna in saida:
            saida[coluna] = saida[coluna].map(SITUACOES).fillna(saida[coluna])
    return saida.rename(columns=ROTULOS)


def estilizar(tabela: pd.DataFrame, colunas: list[str], casas: dict[str, int]):
    """Tabela rotulada com números em pt-BR; a ordenação continua numérica."""
    formatos = {
        ROTULOS.get(coluna, coluna): (lambda x, n=n: formatar(x, n))
        for coluna, n in casas.items()
        if coluna in colunas
    }
    return preparar(tabela, colunas).style.format(formatos)


_INICIO_DE_FORMULA = ("=", "+", "-", "@", "\t", "\r")


def neutralizar_formulas(tabela: pd.DataFrame) -> pd.DataFrame:
    """Prefixa textos que um editor de planilhas executaria; números não mudam."""
    def proteger(valor):
        return f"'{valor}" if isinstance(valor, str) and valor.startswith(_INICIO_DE_FORMULA) else valor

    saida = tabela.copy()
    for coluna in saida.select_dtypes(exclude=["number", "bool", "datetime"]).columns:
        saida[coluna] = saida[coluna].map(proteger)
    return saida


def baixar_csv(rotulo: str, tabela: pd.DataFrame, arquivo: str, chave: str) -> None:
    st.download_button(
        rotulo,
        data=neutralizar_formulas(tabela).to_csv(index=False).encode("utf-8-sig"),
        file_name=arquivo,
        mime="text/csv",
        key=chave,
    )


def listar_analises(
    gold: Path, nome_relatorio: str, arquivos: tuple[str, ...], chaves: set[str]
) -> tuple[dict[str, dict], list[str]]:
    """Análises completas publicadas e as pastas que não puderam ser usadas."""
    analises, problemas = {}, []
    for relatorio in sorted(gold.glob(f"*/{nome_relatorio}")):
        pasta = relatorio.parent
        try:
            dados = json.loads(relatorio.read_text(encoding="utf-8"))
            ausentes = [n for n in arquivos if not (pasta / n).is_file()]
            if ausentes or not chaves <= dados.keys():
                raise ValueError("produtos incompletos ou de versão anterior do pipeline")
            rotulo = (
                f"{dados['nome_ti']} ({dados['codigo_ti']}) · {dados['ano_inicial']}–{dados['ano_final']}"
                f" · entorno de {formatar(dados['buffer_m'] / 1000, 1)} km"
            )
            analises[rotulo] = {**dados, "pasta": pasta}
        except (OSError, ValueError, KeyError, TypeError) as exc:
            problemas.append(f"{pasta.name}: {exc}")
    return analises, problemas


@st.cache_data(show_spinner=False, max_entries=64)
def _sha256(caminho: str, versao_arquivo: int) -> str:
    with open(caminho, "rb") as arquivo:
        return hashlib.file_digest(arquivo, "sha256").hexdigest()


def avisos_de_consistencia(pasta: Path, relatorio: dict, territorios: Path | None = None) -> list[str]:
    """Publicação incompleta ou produto gerado sobre outra versão do limite territorial.

    Relatórios anteriores ao registro dos hashes não geram aviso.
    """
    avisos = []
    divergentes = [
        nome for nome, esperado in relatorio.get("produtos", {}).items()
        if not (pasta / nome).is_file() or _sha256(str(pasta / nome), versao(pasta / nome)) != esperado
    ]
    if divergentes:
        avisos.append(
            f"Os arquivos e o relatório da execução divergem ({', '.join(divergentes)}): a publicação "
            "pode ter ficado incompleta. Reexecute o pipeline."
        )
    if territorios and territorios.is_file():
        usados = {
            fonte.get("sha256") for fonte in relatorio.get("fontes", [])
            if Path(fonte.get("path", "")).name == territorios.name
        } - {None}
        if usados and _sha256(str(territorios), versao(territorios)) not in usados:
            avisos.append(
                "Os limites territoriais mudaram depois desta análise. Reexecute o pipeline."
            )
    return avisos


def aviso_entorno(sobreposicao: dict | None) -> str:
    """Texto sobre o entorno, com a sobreposição medida pela Gold da própria análise."""
    base = "O entorno é uma faixa geométrica e não representa uma área sem proteção."
    if sobreposicao is None:
        return (f"{base} Ele pode incluir outras terras indígenas; esta análise foi gerada sem esse "
                "cálculo (reexecute o pipeline).")
    territorios = sobreposicao["territorios"]
    if not territorios:
        return (f"{base} Nesta análise, nenhuma outra terra indígena ocupa "
                f"{formatar(sobreposicao['area_minima_ha'], 0)} ha ou mais dele.")
    nomes = ", ".join(f"{t['nome_ti']} ({t['codigo_ti']})" for t in territorios)
    return (
        f"{base} {formatar(sobreposicao['percentual_entorno'], 1, '%')} dele "
        f"({formatar(sobreposicao['area_ha'], 0, ' ha')}) está sobre outras terras indígenas: {nomes}."
    )


def enquadrar(bounds, *, zoom_min: float = 3, zoom_max: float = 13) -> pdk.ViewState:
    """Enquadramento apenas visual; não altera coordenadas nem medidas analíticas."""
    west, south, east, north = map(float, bounds)
    span = max(east - west, north - south, 0.001)
    return pdk.ViewState(
        longitude=(west + east) / 2,
        latitude=(south + north) / 2,
        zoom=max(zoom_min, min(zoom_max, math.log2(360 / span) + ZOOM_OFFSET)),
        pitch=0,
        bearing=0,
    )


class CompactDeck(pdk.Deck):
    """O PyDeck indenta o JSON; em mapas grandes, os espaços superam os próprios dados."""

    def to_json(self) -> str:
        return json.dumps(self, sort_keys=True, default=default_serialize, separators=(",", ":"))


def _rgb(cor) -> str:
    return f"rgb({cor[0]},{cor[1]},{cor[2]})"


def legenda(itens: list[tuple[list[int], str]]) -> None:
    """Legenda cartográfica: uma amostra de cor por classe."""
    st.markdown(
        " &nbsp; ".join(
            f'<span style="display:inline-block;width:12px;height:12px;background:{_rgb(cor)};'
            f'border:1px solid #777"></span> {html.escape(texto)}'
            for cor, texto in itens
        ),
        unsafe_allow_html=True,
    )


def escala_divergente(negativo, neutro, positivo, rotulos: tuple[str, str, str]) -> None:
    esquerda, meio, direita = map(html.escape, rotulos)
    st.markdown(
        f'<div style="max-width:420px">'
        f'<div style="height:12px;border:1px solid #777;background:linear-gradient(to right,'
        f'{_rgb(negativo)},{_rgb(neutro)},{_rgb(positivo)})"></div>'
        f'<div style="display:flex;justify-content:space-between;font-size:0.85em">'
        f"<span>{esquerda}</span><span>{meio}</span><span>{direita}</span></div></div>",
        unsafe_allow_html=True,
    )


def eixo_numerico() -> alt.Axis:
    """Eixo numérico em pt-BR: o formato padrão do Vega escreve 12,000."""
    troca = "replace(replace(replace(format(datum.value, ',~f'), /,/g, 'X'), '.', ','), /X/g, '.')"
    return alt.Axis(labelExpr=troca)


def grafico_anual(dados: pd.DataFrame, y: str, titulo: str, cor: str | None = None) -> None:
    """Série por ano; o ano é categórico para não receber separador de milhar."""
    codificacao = {
        "x": alt.X(field="ano", type="ordinal", title="Ano"),
        "y": alt.Y(field=y, type="quantitative", title=titulo, axis=eixo_numerico()),
    }
    if cor:
        codificacao["color"] = alt.Color(
            field=cor, type="nominal", legend=alt.Legend(title=None, orient="bottom", columns=2, labelLimit=400)
        )
    dicas = dados[["ano", y] + ([cor] if cor else [])].assign(valor=dados[y].map(lambda v: formatar(v, 2)))
    codificacao["tooltip"] = [alt.Tooltip(field="ano", type="ordinal", title="Ano"),
                              alt.Tooltip(field="valor", type="nominal", title=titulo)]
    if cor:
        codificacao["tooltip"].insert(0, alt.Tooltip(field=cor, type="nominal", title="TI"))
    st.altair_chart(alt.Chart(dicas.assign(**{y: dados[y]})).mark_line().encode(**codificacao), width="stretch")


def grafico_barras(
    dados: pd.DataFrame, categoria: str, valor: str, titulo: str, *, ordem: str | None = "-x"
) -> None:
    """Barras horizontais; `ordem=None` preserva a ordem das linhas."""
    st.altair_chart(
        alt.Chart(dados[[categoria, valor]]).mark_bar().encode(
            x=alt.X(field=valor, type="quantitative", title=titulo, axis=eixo_numerico()),
            y=alt.Y(field=categoria, type="nominal", sort=ordem, title=None, axis=alt.Axis(labelLimit=320)),
        ),
        width="stretch",
    )
