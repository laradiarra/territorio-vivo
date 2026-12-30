"""
Módulo de configuração do Território Vivo.

Responsável por centralizar os parâmetros de configuração
do projeto, incluindo caminhos de diretórios, fontes de
dados e destinos de armazenamento.

Não executa operações de extração, transformação,
validação ou persistência de dados.
"""

from pathlib import Path

# Diretório raiz do projeto
BASE_DIR = Path(__file__).resolve().parents[2]

# Diretórios de dados
DATA_DIR = BASE_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
SILVER_DIR = DATA_DIR / "silver"
GOLD_DIR = DATA_DIR / "gold"

# Fonte: Terras Indígenas - FUNAI
FUNAI_DIR = RAW_DIR / "funai"

TI_RAW_PATH = (
    FUNAI_DIR
    / "tis_poligonais"
    / "tis_poligonais.shp"
)
TI_RAW_ENCODING = "Windows-1252"

TI_SILVER_PATH = (
    SILVER_DIR
    / "territorio"
    / "terras_indigenas.parquet"
)

# Fonte: trechos de drenagem BHO6 - ANA (PoC 002)
BHO6_RAW_PATH = RAW_DIR / "ana" / "bho6" / "geoft_bho_trecho_drenagem.gpkg"
HIDROGRAFIA_SILVER_PATH = SILVER_DIR / "hidrografia" / "trechos_drenagem.parquet"
HIDROGRAFIA_GOLD_DIR = GOLD_DIR / "hidrografia"

# Fonte: MapBiomas Água - Coleção 5 (PoC 003)
MAPBIOMAS_AGUA_RAW_PATH = (
    RAW_DIR
    / "mapbiomas"
    / "agua"
    / "MAPBIOMAS-BRAZIL-WATER-ANNUAL-SURFACE-WATER-COLLECTION_5-INDIGENOUS_TERRITORIES.xlsm"
)
MAPBIOMAS_AGUA_SILVER_PATH = SILVER_DIR / "mapbiomas" / "superficie_agua_anual_ti.parquet"
AGUA_GOLD_DIR = GOLD_DIR / "agua"

# Fonte: MapBiomas Cobertura e Uso da Terra - Coleção 11 (PoC 004)
MAPBIOMAS_COBERTURA_DIR = RAW_DIR / "mapbiomas" / "cobertura"
# Recorte local da TI Alto Turiaçu; `{ano}` é substituído pelo ano analisado.
MAPBIOMAS_COBERTURA_RASTER = "alto_turiacu_cobertura_{ano}.tif"
MAPBIOMAS_LEGENDA_PATH = (
    MAPBIOMAS_COBERTURA_DIR / "legend_code_mapbiomas_brazil_collection_11.csv"
)
COBERTURA_SILVER_DIR = SILVER_DIR / "cobertura_terra"
COBERTURA_GOLD_DIR = GOLD_DIR / "cobertura_terra"

# Fonte: MapBiomas Alerta - alertas publicados (PoC 005)
ALERTAS_RAW_PATH = (
    RAW_DIR
    / "mapbiomas"
    / "alerta"
    / "alertas_publicados_BR_20261219-1207_plataforma.shp"
)
ALERTAS_SILVER_DIR = SILVER_DIR / "alertas"
ALERTAS_GOLD_DIR = GOLD_DIR / "alertas"
