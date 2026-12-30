"""Valores visuais da dashboard. Módulo puro: não importa Streamlit.

`.streamlit/config.toml` repete parte destes valores; um teste garante que coincidem.
"""

from __future__ import annotations

# Paleta institucional
PRIMARY = "#193D32"  # marca, navegação e títulos
SECONDARY = "#43866B"  # destaques gráficos
# Variante de `SECONDARY` para texto e preenchimentos com texto branco:
# o original dá 4,3:1 sobre branco, abaixo dos 4,5:1 exigidos para texto normal.
ACTION = "#3A735C"
ACCENT = "#A8C5AC"  # destaques suaves
BACKGROUND = "#F4F2EA"
SURFACE = "#FFFFFF"
TEXT_PRIMARY = "#252E2B"
TEXT_SECONDARY = "#52665C"
BORDER = "#D8DED8"

# Paleta temática: identifica o domínio. Não usar o conjunto como paleta
# categórica de um mesmo gráfico: água e território se confundem na deuteranopia.
AGUA = "#287D9A"
VEGETACAO = "#43866B"
USO_DO_SOLO = "#C58B39"
PRESSAO = "#B84232"
TERRITORIO = "#776B9A"
SEM_INFORMACAO = "#A4AAA5"

# Cores semânticas da interface: (texto, fundo). Distintas das temáticas.
SUCESSO = ("#1F6B3A", "#E6F2E9")
ATENCAO = ("#7A5200", "#FBF0D5")
ERRO = ("#96231A", "#FAE7E5")
INFORMACAO = ("#1F5E75", "#E5F0F4")
NEUTRO = (TEXT_SECONDARY, "#ECEEE9")
AUSENCIA = ("#555B57", "#EEF0EE")

# Cartografia
LIMITE_TI = "#4E4470"  # tom escuro do território: separa-se da água pela luminosidade
LIMITE_ENTORNO = TERRITORIO
ESPESSURA_LIMITE_TI = 2.5  # pixels
ESPESSURA_LIMITE_ENTORNO = 1.5
FEICAO_SELECIONADA = "#D35400"
ESPESSURA_SELECIONADA = 4
OPACIDADE_PADRAO = 0.85

# Zonas das análises (validado: distinção CVD na faixa mínima, sempre com legenda).
ZONA_INTERIOR = "#2E8B66"
ZONA_ENTORNO = USO_DO_SOLO

# Variação da água: divergente centrada em zero.
REDUCAO = PRESSAO
SEM_MUDANCA = "#F2F0EA"
AUMENTO = AGUA
NAO_CALCULAVEL = "#6E7470"

# Alertas por ano de detecção: um só matiz, claro (antigo) para escuro (recente).
RAMPA_PRESSAO = ("#E39A8C", "#D77C6C", "#C85F4E", "#B84232", "#98362A", "#782A21", "#581E18")
# Área alterada na matriz de transição (uso do solo).
RAMPA_USO_DO_SOLO = ("#F3E3C3", USO_DO_SOLO, "#6E4A14")
CLASSE_MANTIDA = "#C5CBC6"

# Séries categóricas sem significado temático (comparação entre TIs, até oito).
CATEGORICAS = ("#257DE0", "#F47230", "#00B894", "#F2A600", "#EE7FAC", "#008A17", "#6A4CE2", "#EC4647")

# Tipografia: nenhuma fonte é baixada; vale a primeira instalada na máquina.
FONTE_TEXTO = "Inter, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif"
FONTE_TITULO = "Manrope, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif"
FONTE_CODIGO = "'IBM Plex Mono', Consolas, 'Liberation Mono', monospace"
TAMANHO_TEXTO = 15
TAMANHO_PAGINA = 30
TAMANHO_SECAO = 22
TAMANHO_COMPONENTE = 17
TAMANHO_METADADO = 13
TAMANHO_KPI = 32

# Geometria
ESPACOS = (4, 8, 12, 16, 24, 32, 48)
RAIO = 6
LARGURA_INDICADOR = 220  # px; grupos quebram a linha em vez de truncar o valor
LARGURA_INDICADOR_COMPACTO = 135  # três por linha dentro de um grupo por zona
LARGURA_GRUPO_ZONA = 480  # dois grupos lado a lado quando há espaço
ALTURA_MAPA = 520
# Largura típica de um mapa principal, usada só para o enquadramento inicial.
LARGURA_MAPA = 620
