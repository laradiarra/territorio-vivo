"""Componentes de interface reutilizáveis. Recebem valores prontos; não calculam indicadores."""

from __future__ import annotations

import html
import math
from dataclasses import dataclass

import streamlit as st

from design_system import tokens
from ui_comum import formatar, url_documento


# --- cabeçalhos -------------------------------------------------------------

def cabecalho_pagina(
    titulo: str, *, abrangencia: str | None = None, piloto: str | None = None,
    descricao: str | None = None,
) -> None:
    """Título compacto com a abrangência: nacional ou restrita a um estudo piloto."""
    st.title(titulo)
    if piloto is not None:
        st.badge(f"Estudo piloto: {piloto}" if piloto else "Estudo piloto",
                 icon=":material/location_on:", color="orange")
    elif abrangencia:
        st.badge(abrangencia, icon=":material/public:", color="green")
    if descricao:
        st.caption(descricao)


def cabecalho_secao(titulo: str, descricao: str | None = None) -> None:
    st.subheader(titulo)
    if descricao:
        st.caption(descricao)


def titulo_componente(titulo: str) -> None:
    st.markdown(f"#### {titulo}")


# --- indicadores ------------------------------------------------------------

@dataclass(frozen=True)
class Indicador:
    """Nome e valor já formatado (com unidade, quando houver)."""

    nome: str
    valor: str
    contexto: str | None = None
    ajuda: str | None = None


def indicador_variacao(
    nome: str, valor, casas: int = 1, unidade: str = "", *, ausente: str = "Sem dado",
    ajuda: str | None = None,
) -> Indicador:
    """Sinal explícito e direção por extenso: não depende de cor."""
    texto = formatar(valor, casas, unidade, ausente=ausente)
    if texto == ausente or not math.isfinite(float(valor)):
        return Indicador(nome, texto, ajuda=ajuda)
    if float(valor) > 0:
        return Indicador(nome, f"+{texto}", "Aumento", ajuda)
    return Indicador(nome, texto, "Redução" if float(valor) < 0 else "Sem mudança", ajuda)


def grupo_indicadores(
    indicadores: list[Indicador], titulo: str | None = None, *, largura: int = tokens.LARGURA_INDICADOR
) -> None:
    if titulo:
        titulo_componente(titulo)
    with st.container(horizontal=True, gap="small" if largura < tokens.LARGURA_INDICADOR else "medium"):
        for item in indicadores:
            with st.container(width=largura):
                st.metric(item.nome, item.valor, help=item.ajuda)
                if item.contexto:
                    st.caption(item.contexto)


def mapa_e_leitura(chave: str) -> list:
    """Mapa (2/3) e leitura (1/3); empilham em telas médias (regra em `styles.css`)."""
    return st.container(key=f"tv_lado_{chave}").columns([2, 1])


def ficha(itens: list[tuple[str, str]]) -> None:
    """Identificação compacta: atributos que não são medidas não viram KPI."""
    corpo = "".join(
        f"<div><dt>{html.escape(str(nome))}</dt><dd>{html.escape(str(valor))}</dd></div>"
        for nome, valor in itens
    )
    st.markdown(f'<dl class="tv-ficha">{corpo}</dl>', unsafe_allow_html=True)


def metadados(
    *, fonte: str, recorte: str | None = None, territorio: str | None = None, metodo: str | None = None
) -> None:
    """Procedência dos indicadores de um grupo."""
    campos = (("Fonte", fonte), ("Recorte", recorte), ("Território", territorio), ("Método", metodo))
    def valor(texto: str) -> str:
        seguro = html.escape(texto)
        if not texto.startswith("docs/"):
            return seguro
        return f'<a href="{html.escape(url_documento(texto))}" target="_blank">{seguro}</a>'

    texto = " · ".join(f"<b>{n}:</b> {valor(v)}" for n, v in campos if v)
    st.markdown(f'<p class="tv-meta">{texto}</p>', unsafe_allow_html=True)


def nota_metodologica(avisos: list[str] | tuple[str, ...], titulo: str = "Como ler estes dados") -> None:
    itens = "".join(f"<li>{html.escape(aviso)}</li>" for aviso in avisos)
    st.markdown(
        f'<div class="tv-nota"><strong>{html.escape(titulo)}</strong><ul>{itens}</ul></div>',
        unsafe_allow_html=True,
    )


# --- estados ----------------------------------------------------------------

# tipo -> (função do Streamlit, ícone, título)
ESTADOS = {
    "nao_processado": ("info", ":material/pending:", "Análise ainda não processada"),
    "sem_cobertura": ("info", ":material/layers_clear:", "Sem cobertura da fonte"),
    "sem_resultado": ("info", ":material/filter_alt_off:", "Sem resultado para os filtros"),
    "indisponivel": ("error", ":material/folder_off:", "Arquivo indisponível"),
    "inconsistente": ("warning", ":material/sync_problem:", "Dados inconsistentes ou desatualizados"),
    "falha": ("error", ":material/error:", "Falha de leitura ou processamento"),
}


def estado(tipo: str, mensagem: str) -> None:
    """Valor zero observado não é um estado: aparece como número no próprio indicador."""
    funcao, icone, titulo = ESTADOS[tipo]
    getattr(st, funcao)(f"**{titulo}.** {mensagem}", icon=icone)


# --- profundidade -----------------------------------------------------------

def fundamentacao():
    """Último nível da página: metodologia, fontes e limitações."""
    return st.expander("Metodologia, fontes e limitações", icon=":material/menu_book:")


# --- tabelas ----------------------------------------------------------------

def tabela(dados, **opcoes) -> None:
    opcoes.setdefault("hide_index", True)
    st.dataframe(dados, width="stretch", **opcoes)
