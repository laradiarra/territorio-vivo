"""Constantes do contrato espacial e analítico da PoC 005."""

from territorio_vivo.processing.zonas import CRS_AREA, ENTORNO, INTERIOR, M2_POR_HA, ZONAS

__all__ = ["CRS_AREA", "ENTORNO", "INTERIOR", "M2_POR_HA", "ZONAS"]

FONTE = "MapBiomas Alerta - alertas publicados"

# Parâmetros do caso piloto (todos substituíveis na execução).
CODIGO_TI = "1501"
ANO_INICIAL = 2019
ANO_FINAL = 2025
DISTANCIA_KM = 10.0

# A base não tem detecções anteriores: um ano sem cobertura viraria um falso zero.
ANO_MINIMO_FONTE = 2019

CRS_FONTE = "EPSG:4674"
# Interseções menores que isto são contato de borda ou ruído numérico, não área.
AREA_MINIMA_M2 = 1.0
# Divergência relativa entre área informada e calculada que gera aviso.
DIVERGENCIA_AREA_PCT = 20.0

# Nome na fonte -> nome na Silver.
COLUNAS_FONTE = {
    "codealerta": "codigo_alerta",
    "fonte": "fontes_deteccao",
    "bioma": "bioma",
    "estado": "estado",
    "municipio": "municipio",
    "areaha": "area_informada_ha",
    "anodetec": "ano_deteccao",
    "datadetec": "data_deteccao",
    "dtimgant": "data_imagem_anterior",
    "dtimgdep": "data_imagem_posterior",
    "dtpubli": "data_publicacao",
    "vpressao": "vetor_pressao",
}
COLUNAS_TEXTO = ["fontes_deteccao", "bioma", "estado", "municipio", "vetor_pressao"]
COLUNAS_DATA = [
    "data_deteccao", "data_imagem_anterior", "data_imagem_posterior", "data_publicacao",
]
COLUNAS_SILVER = [
    *COLUNAS_FONTE.values(), "area_calculada_ha", "versao_fonte", "geometry",
]

# Categorias da fonte -> rótulo exibido. Categoria nova aparece com o próprio código.
VETOR_AUSENTE = "nao_informado"
VETORES = {
    "agriculture": "Agropecuária",
    "ilegal_mining": "Mineração ilegal (classificação da fonte)",
    "mining": "Mineração",
    "urban_expansion": "Expansão urbana",
    "natural_cause": "Causa natural",
    "roads": "Estradas",
    "renewable_energy_project": "Projeto de energia renovável",
    "reservoir_or_dam": "Reservatório ou barragem",
    "aquaculture": "Aquicultura",
    "others": "Outros",
    VETOR_AUSENTE: "Não informado",
}

SILVER_FILE = "alertas_desmatamento.parquet"
SILVER_REPORT = "relatorio_qualidade_alertas.json"
SILVER_FILES = (SILVER_FILE, SILVER_REPORT)

INTERSECOES_FILE = "intersecoes_alertas.parquet"
ZONAS_FILE = "zonas_analise.parquet"
INDICADORES_FILE = "indicadores_alertas.parquet"
SERIE_FILE = "serie_anual_alertas.parquet"
VETORES_FILE = "indicadores_vetor_pressao.parquet"
GOLD_REPORT = "relatorio_execucao_alertas.json"
GOLD_FILES = (INTERSECOES_FILE, ZONAS_FILE, INDICADORES_FILE, SERIE_FILE, VETORES_FILE)
