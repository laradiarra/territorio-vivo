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