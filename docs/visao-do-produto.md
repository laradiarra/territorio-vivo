# Visão do produto: Território Vivo

| | |
|---|---|
| Versão do documento | 0.1 |
| Data | 16/12/2026 |
| Responsável | Lara Diarra |
| Status | Aprovado |

> **Nota de 27/12/2026:** este é o documento original, mantido como referência. As PoCs 001 e 002 seguiram outro recorte: terras indígenas de todo o país, com dados da Funai e da ANA. O estado atual está no [README](../README.md).

## Visão

Uma plataforma que transforma dados territoriais e ambientais dispersos em informação confiável e comparável no tempo, para entender onde e com que intensidade um território está sendo transformado.

## Problema

Os dados existem, mas estão em instituições, formatos e periodicidades diferentes. Cruzá-los exige trabalho manual repetido, difícil de reproduzir e de atualizar.

## Para quem

**Usuário principal:** analista de uma organização socioambiental, consultoria ou órgão de planejamento que precisa acompanhar transformações em um território sem montar a base do zero a cada análise.

Outros públicos (pesquisa acadêmica, gestão pública) entram à medida que o produto evolui.

## Proposta de valor

- Fontes públicas coletadas e atualizadas automaticamente.
- Dados validados, com origem e data de cada camada registradas.
- Indicadores calculados da mesma forma em todos os períodos e recortes.
- Resultados consultáveis em mapa, painel e relatório.

## Escopo do MVP (v0.1 a v0.3)

- **Recorte:** Cerrado no Distrito Federal e entorno (RIDE-DF).
- **Fontes iniciais:** desmatamento (PRODES Cerrado) ou focos de calor (INPE) na v0.1; limites municipais (IBGE), unidades de conservação e rodovias nas versões seguintes.
- **Indicadores iniciais:** área convertida por município e ano; focos de calor dentro e no entorno de unidades de conservação.

## Fora do escopo inicial

- Processamento de imagens de satélite brutas (Sentinel, Landsat).
- Outros biomas e outros tipos de território.
- Interface web própria (Django, React).
- Índice composto de pressão territorial com pesos definitivos: será proposto na v0.3 com justificativa metodológica documentada.

## Critérios de sucesso do MVP

- Rodar o pipeline de uma fonte recria a camada no PostGIS do zero, sem duplicar registros.
- Cada registro armazenado tem fonte, data de coleta e versão da camada.
- Os indicadores podem ser recalculados para outro recorte apenas trocando o arquivo de configuração.
- A autora consegue explicar cada etapa do pipeline sem apoio externo.

## Princípios

- Rastreabilidade: todo dado sabe de onde veio.
- Reprodutibilidade: qualquer pessoa consegue recriar a base a partir do código.
- Evolução incremental: cada versão entrega algo útil sozinha.
- Transparência sobre limitações: cobertura e atualização de cada fonte são documentadas.
