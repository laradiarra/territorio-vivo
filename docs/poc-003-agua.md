# PoC 003 — Superfície de água nas terras indígenas

## Objetivo

Acompanhar a superfície de água mapeada pelo MapBiomas em cada terra indígena entre 1985 e 2025, comparar territórios e apoiar a priorização de investigações. Não mede volume, qualidade nem disponibilidade de água.

## Arquitetura

```mermaid
flowchart LR
    R["Raw: MapBiomas Água, Coleção 5 (.xlsm)"] --> S["Silver: série TI × ano"]
    S --> G["Gold: série e indicadores para todas as TIs"]
    H["Gold hidrográfica (PoC 002): universo territorial"] --> G
    G --> D["Dashboard"]
```

| Arquivo | Responsabilidade |
|---|---|
| `mapbiomas_agua/contrato.py` | Anos, quinquênios, situações, unidades e nomes de arquivos; fonte única das constantes. |
| `mapbiomas_agua/silver.py` | Lê a aba `WATER_SURFACE`, valida e converte o formato largo em série. |
| `mapbiomas_agua/gold.py` | Valida o contrato, integra com o universo territorial e calcula indicadores. |
| `mapbiomas_agua/pipeline.py` | Prepara em temporários, verifica as fontes e publica. |
| `mapbiomas_agua/__main__.py` | Linha de comando. |

A PoC 003 não importa código da PoC 002; depende apenas do arquivo `indicadores_hidrograficos.parquet`.

## Execução

```powershell
python -m territorio_vivo.mapbiomas_agua                  # Silver e Gold
python -m territorio_vivo.mapbiomas_agua --etapa silver   # só a Silver
python -m territorio_vivo.mapbiomas_agua --etapa gold     # só a Gold, a partir da Silver existente
```

Os caminhos podem ser trocados com `--raw`, `--silver`, `--hidrografia` e `--gold-dir`.

Arquivo de entrada esperado em `data/raw/mapbiomas/agua/`:
`MAPBIOMAS-BRAZIL-WATER-ANNUAL-SURFACE-WATER-COLLECTION_5-INDIGENOUS_TERRITORIES.xlsm`. O arquivo é lido com `openpyxl`, que não executa macros.

## Contratos

### Silver — `superficie_agua_anual_ti.parquet`

Grão: TI × ano. Chave primária: `codigo_ti`, `ano`.

| Campo | Tipo | Uso |
|---|---|---|
| `codigo_ti` | texto | `GEOCODE` da fonte; corresponde ao código da Funai. |
| `ano` | int16 | 1985 a 2025. |
| `area_agua_ha` | float64 | Superfície de água mapeada, em hectares. Zero é um valor observado. |
| `classe_id`, `classe_nome` | int16, texto | Classe de água (1). |
| `categoria_fonte`, `nome_ti_mapbiomas` | texto | Proveniência. |

**Reprovam a execução:** colunas ausentes; anos fora do contrato; planilha vazia; identificação nula; `GEOCODE` inválido ou duplicado; classe diferente de 1; área vazia, não finita ou negativa.

### Gold — série (`superficie_agua_territorial_anual.parquet`)

Uma linha por TI e ano, para **todas** as TIs da hidrografia. Para TIs sem linha no MapBiomas, `status_mapbiomas` é `SEM_REGISTRO` e as medidas são nulas.

### Gold — indicadores (`indicadores_agua_territorial.parquet`)

Uma linha por TI. Reúne os indicadores da PoC 002 e:

| Campo | Fórmula |
|---|---|
| `media_1985_1989_ha`, `media_2021_2025_ha` | Média aritmética das áreas anuais do quinquênio. |
| `variacao_ha` | Média recente menos média inicial. |
| `variacao_pct` | 100 × `variacao_ha` / média inicial. **Nula quando a média inicial é zero.** |
| `area_agua_2025_km2` | Área de 2025 em hectares ÷ 100. |
| `pct_area_com_agua_2025` | 100 × área de água em 2025 / `area_calculada_ha` (Funai). |
| `area_media/minima/maxima_historica_ha`, `anos_observados` | Estatísticas da série completa. |

**Reprovam a execução:** chave TI-ano duplicada; código territorial nulo ou duplicado; área nula, não finita ou negativa; série diferente de 1985–2025; código MapBiomas sem correspondência territorial.

## Rastreabilidade e publicação

Cada execução gera um `run_id`, registrado em `relatorio_qualidade_superficie_agua.json` (Silver) e `relatorio_execucao_agua.json` (Gold), com data UTC e tamanho, data de modificação e SHA-256 das fontes.

Todas as saídas são preparadas em temporários e publicadas apenas se as duas etapas passarem. A substituição é atômica por arquivo, não entre arquivos; o relatório Gold é o último. Não execute duas publicações simultâneas no mesmo destino. Reexecuções com as mesmas fontes produzem as mesmas tabelas; só os relatórios mudam (identificador e data).

Depois de republicar a PoC 001 ou a 002, execute `--etapa gold`: a Gold de água copia atributos da hidrografia, e a dashboard avisa quando eles divergem.

## Resultados de referência (dezembro de 2026)

| Medida | Resultado |
|---|---:|
| TIs na planilha | 583 |
| Registros Silver | 23.903 |
| Registros anuais iguais a zero | 2.176 |
| TIs na Gold | 668 |
| TIs sem registro MapBiomas | 85 |
| Registros da série Gold | 27.388 |
| TIs com redução / aumento / sem mudança | 447 / 127 / 9 |
| TIs com registro e média inicial zero | 32 |
| Soma das superfícies em 2025 | 7.379,3 km² |
| Variação da soma entre quinquênios | −25,3% |

## Limitações

- **Geometrias diferentes.** O MapBiomas agrega sobre os limites que utiliza (categoria "Terras Indígenas (FUNAI, 2026)"); as proporções dividem pela área calculada a partir do Shapefile local. Os limites podem divergir. Na cópia analisada, nenhum registro tem área de água maior que a área da TI.
- **Dupla contagem.** Há 124 pares de TIs com sobreposição superior a 1 ha (cerca de 793 mil ha somando as interseções par a par). Totais nacionais podem contar a mesma água mais de uma vez.
- **Bases pequenas** geram percentuais muito altos (máximo observado de cerca de 8.550%). Leia junto com a variação em hectares.
- **Sensibilidade ao período.** A comparação usa dois quinquênios e não é um teste de tendência. A soma nacional cai de forma abrupta entre 1999 e 2000 (de 10.153 para 7.289 km², cerca de 28%). É uma questão metodológica ainda não esclarecida: a causa não foi investigada e nenhuma é atribuída. A variação entre 1985–1989 e 2021–2025 compara períodos dos dois lados dessa mudança.
- A correspondência por código foi conferida: apenas 2 nomes diferem entre MapBiomas e Funai.

## Fonte e atribuição

Projeto MapBiomas — Coleção 5 da Série Anual de Mapas de Superfície de Água do Brasil. A própria planilha declara os dados públicos e gratuitos mediante citação da fonte.
