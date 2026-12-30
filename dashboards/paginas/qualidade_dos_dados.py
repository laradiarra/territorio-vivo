"""Situação de cada produto publicado e qualidade das fontes."""

import json

import pandas as pd
import streamlit as st

import painel_agua
import painel_hidrografia
from contexto import (
    AGUA_GOLD_DIR, AGUA_REPORT, GOLD_DIR, HIDRO_REPORT, TEMAS_PILOTO, TI_PATH, hidrografia, visao,
)
from design_system.components import cabecalho_pagina, cabecalho_secao, tabela
from territorio_vivo.mapbiomas_agua.contrato import GOLD_REPORT as AGUA_GOLD_REPORT
from ui_comum import avisos_de_consistencia, listar_analises


def situacao(pasta, relatorio) -> str:
    if not relatorio.is_file():
        return "Não processado"
    try:
        dados = json.loads(relatorio.read_text(encoding="utf-8"))
        return "Inconsistente" if avisos_de_consistencia(pasta, dados) else "Publicado"
    except (OSError, ValueError):
        return "Relatório ilegível"


cabecalho_pagina("Qualidade dos dados",
                 descricao="Situação das publicações e limitações das fontes.")
linhas = [
    ("Camada territorial", "Publicada" if TI_PATH.is_file() else "Não processada"),
    ("Drenagem", situacao(GOLD_DIR, HIDRO_REPORT)),
    ("Superfície de água", situacao(AGUA_GOLD_DIR, AGUA_GOLD_DIR / AGUA_GOLD_REPORT)),
]
for gold, relatorio, arquivos, chaves, tema, _ in TEMAS_PILOTO:
    analises, problemas = listar_analises(gold, relatorio, arquivos, chaves)
    for analise in analises.values():
        avisos = avisos_de_consistencia(analise["pasta"], analise, TI_PATH)
        linhas.append((f"{tema}: {analise['nome_ti']}", "Inconsistente" if avisos else "Publicado"))
    linhas += [(f"{tema}: {p}", "Incompleto") for p in problemas]
    if not analises and not problemas:
        linhas.append((tema, "Não processado"))
cabecalho_secao("Publicações")
tabela(pd.DataFrame(linhas, columns=["Produto", "Situação"]))

tema = visao("qualidade_tema", "Fonte", ["Drenagem", "Superfície de água"])
hidro = hidrografia()
if tema == "Drenagem":
    if hidro:
        painel_hidrografia.render_qualidade(hidro[1])
else:
    agua = painel_agua.carregar_agua(AGUA_GOLD_DIR, hidro[0] if hidro else None)
    if agua:
        painel_agua.render_qualidade(agua, AGUA_REPORT)
