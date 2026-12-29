"""Constantes do contrato espacial e analítico da PoC 004."""

COLECAO = "MapBiomas Brasil - Cobertura e Uso da Terra - Coleção 11"

# Parâmetros do incremento inicial (todos substituíveis na execução).
CODIGO_TI = "1501"
ANO_INICIAL = 2000
ANO_FINAL = 2025
BUFFER_M = 10_000.0
# Fração máxima (%) de pixels NoData tolerada na área de estudo.
TOLERANCIA_SEM_DADOS_PCT = 0.0

INTERIOR = "interior"
ENTORNO = "entorno"
ZONAS = (INTERIOR, ENTORNO)

# Situação de cada combinação zona × ano × classe.
OBSERVADA = "OBSERVADA"  # classe mapeada na zona
AUSENTE = "AUSENTE_NA_ZONA"  # zona observada, classe não encontrada: área zero
SEM_DADOS = "SEM_DADOS"  # zona sem pixel válido: área nula, não zero

M2_POR_HA = 10_000

# Classes da Coleção 11 destacadas no mapa de mudanças.
FORMACAO_FLORESTAL = 3
PASTAGEM = 15
MOSAICO_DE_USOS = 21
MINERACAO = 30

# Categorias do GeoTIFF: código -> (rótulo, origem, destino, cor RGBA).
MUDANCA_SEM_DADOS = 255
CLASSE_MANTIDA = 0
OUTRAS_TRANSICOES = 5
MUDANCAS_DESTACADAS = {
    1: (FORMACAO_FLORESTAL, PASTAGEM),
    2: (FORMACAO_FLORESTAL, MOSAICO_DE_USOS),
    3: (PASTAGEM, FORMACAO_FLORESTAL),
    4: (FORMACAO_FLORESTAL, MINERACAO),
}
CATEGORIAS_MUDANCA = {
    CLASSE_MANTIDA: ("Classe mantida", (229, 231, 235, 255)),
    1: ("Formação Florestal para Pastagem", (217, 95, 2, 255)),
    2: ("Formação Florestal para Mosaico de usos", (230, 171, 2, 255)),
    3: ("Pastagem para Formação Florestal", (27, 158, 119, 255)),
    4: ("Formação Florestal para Mineração", (156, 0, 39, 255)),
    OUTRAS_TRANSICOES: ("Outras transições", (117, 112, 179, 255)),
}

DIM_CLASSES_FILE = "dim_classes_mapbiomas.parquet"
MANIFESTO_FILE = "manifesto_rasters.json"
SILVER_REPORT = "relatorio_qualidade_cobertura.json"
SILVER_FILES = (DIM_CLASSES_FILE, MANIFESTO_FILE, SILVER_REPORT)

COBERTURA_FILE = "cobertura_territorial_anual.parquet"
VARIACAO_FILE = "variacao_cobertura.parquet"
TRANSICOES_FILE = "transicoes_cobertura.parquet"
INDICADORES_FILE = "indicadores_transformacao.parquet"
MAPA_FILE = "mudancas_cobertura.tif"
GOLD_REPORT = "relatorio_execucao_cobertura.json"
GOLD_FILES = (COBERTURA_FILE, VARIACAO_FILE, TRANSICOES_FILE, INDICADORES_FILE, MAPA_FILE)
