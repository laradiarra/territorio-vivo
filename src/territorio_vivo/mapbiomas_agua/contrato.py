"""Constantes do contrato temporal e analítico da PoC 003.

Fonte única para a Silver, a Gold e a dashboard.
"""

COLECAO = "MapBiomas Água - Coleção 5"
ABA = "WATER_SURFACE"
CLASSE_AGUA = 1

ANO_INICIAL = 1985
ANO_FINAL = 2025
ANOS = range(ANO_INICIAL, ANO_FINAL + 1)

# Quinquênios comparados: médias, para reduzir o efeito de anos atípicos.
PERIODO_INICIAL = (ANO_INICIAL, ANO_INICIAL + 4)
PERIODO_RECENTE = (ANO_FINAL - 4, ANO_FINAL)

COM_REGISTRO = "COM_REGISTRO"
SEM_REGISTRO = "SEM_REGISTRO"

HA_POR_KM2 = 100

SERIE_FILE = "superficie_agua_territorial_anual.parquet"
INDICADORES_FILE = "indicadores_agua_territorial.parquet"
SILVER_REPORT = "relatorio_qualidade_superficie_agua.json"
GOLD_REPORT = "relatorio_execucao_agua.json"
