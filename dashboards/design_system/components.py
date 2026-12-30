"""Componentes de interface reutilizáveis. Recebem valores prontos; não calculam indicadores."""

from __future__ import annotations

import html
import math
from dataclasses import dataclass

import streamlit as st

from design_system import tokens
from design_system.theme import NOME, SUBTITULO
from ui_comum import formatar


# --- cabeçalhos -------------------------------------------------------------

def marca_lateral() -> None:
    st.sidebar.markdown(f'<div class="tv-marca">{NOME}</div>', unsafe_allow_html=True)


def cabecalho_aplicacao(contexto: str) -> None:
    st.title(NOME)
    st.caption(f"**{SUBTITULO}** · {contexto}")


def cabecalho_pagina(titulo: str, descricao: str | None = None) -> None:
    st.header(titulo)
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


def grupo_indicadores(indicadores: list[Indicador], titulo: str | None = None) -> None:
    if titulo:
        titulo_componente(titulo)
    with st.container(horizontal=True, gap="medium"):
        for item in indicadores:
            with st.container(width=tokens.LARGURA_INDICADOR):
                st.metric(item.nome, item.valor, help=item.ajuda)
                if item.contexto:
                    st.caption(item.contexto)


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
    texto = " · ".join(f"<b>{n}:</b> {html.escape(v)}" for n, v in campos if v)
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
    "indisponivel": ("error", ":material/folder_off:", "Arquivo indisponível"),
    "inconsistente": ("warning", ":material/sync_problem:", "Dados inconsistentes ou desatualizados"),
    "falha": ("error", ":material/error:", "Falha de leitura ou processamento"),
}


def estado(tipo: str, mensagem: str) -> None:
    """Valor zero observado não é um estado: aparece como número no próprio indicador."""
    funcao, icone, titulo = ESTADOS[tipo]
    getattr(st, funcao)(f"**{titulo}.** {mensagem}", icon=icone)


# --- filtros e tabelas ------------------------------------------------------

def barra_de_filtros(proporcoes: int | list[int]):
    """Colunas dentro de um contorno: deixa claro o que o filtro governa (o bloco abaixo)."""
    return st.container(border=True).columns(proporcoes)


def tabela(dados, **opcoes) -> None:
    opcoes.setdefault("hide_index", True)
    st.dataframe(dados, width="stretch", **opcoes)
