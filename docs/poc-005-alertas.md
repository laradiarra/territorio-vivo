# PoC 005 — Alertas de desmatamento

## Objetivo

Quantificar os alertas publicados pelo MapBiomas Alerta no interior de uma terra indígena e no seu entorno, por ano de detecção e vetor de pressão. O caso piloto é a TI Alto Turiaçu (1501), entorno de 10 km, 2019 a 2025.

Não comprova desmatamento ilegal, não atribui causa e não processa todas as terras indígenas. Os resultados aparecem na aba [Alertas de desmatamento](../dashboards/README.md#alertas-de-desmatamento) da dashboard. É o incremento que encerra a primeira fase experimental do projeto.

## Arquitetura

```mermaid
flowchart LR
    R["Raw: Shapefile nacional de alertas"] -->|bounding box| S["Silver: candidatos do recorte + qualidade"]
    T["Silver territorial (PoC 001)"] --> S
    S --> G["Gold: interseções, zonas, indicadores, série, vetores"]
    T --> G
    G --> D[Dashboard e CSV]
```

| Arquivo | Responsabilidade |
|---|---|
| `alertas_desmatamento/contrato.py` | Parâmetros padrão, mapeamento de colunas, vetores e nomes de arquivos. |
| `alertas_desmatamento/silver.py` | Extração por bounding box, padronização, regras de qualidade e área calculada. |
| `alertas_desmatamento/gold.py` | Zonas, interseções, indicadores e conferências de conservação. |
| `alertas_desmatamento/pipeline.py` | Parâmetros, temporários, verificação das fontes e publicação. |
| `alertas_desmatamento/__main__.py` | Linha de comando. |
| `processing/zonas.py` | Seleção da TI, buffer, sobreposição com outras TIs e nome da análise, compartilhados com a PoC 004. |

A ordem `__main__ → pipeline → gold → silver → contrato` e a independência entre os pipelines são verificadas por `lint-imports`.

## Fonte

MapBiomas Alerta, exportação `alertas_publicados_BR_20261219-1207_plataforma` (Shapefile de 844 MB, 552.459 feições, EPSG:4674, UTF-8) e `colunas.csv`, em `data/raw/mapbiomas/alerta/`. A [página de termos](https://alerta.mapbiomas.org/termos-de-uso/) declara os dados públicos sob CC BY 4.0, mediante citação (consulta de 29/12/2026):

> MapBiomas Alerta – Sistema de Validação e Refinamento de Alertas de Desmatamento com Imagens de Alta Resolução: acessado em [data] através do link: [LINK]

## Execução

Requer a Silver territorial (PoC 001) e os componentes do Shapefile.

```powershell
python -m territorio_vivo.alertas_desmatamento                  # Silver e Gold do caso piloto
python -m territorio_vivo.alertas_desmatamento --etapa silver
python -m territorio_vivo.alertas_desmatamento --etapa gold     # com a Silver existente
python -m territorio_vivo.alertas_desmatamento --codigo-ti 1501 --distancia-km 5 --ano-inicial 2022 --ano-final 2025
```

| Opção | Padrão | Uso |
|---|---|---|
| `--codigo-ti` | `1501` | Código da Funai (somente dígitos). |
| `--distancia-km` | `10` | Largura do entorno. |
| `--ano-inicial`, `--ano-final` | `2019`, `2025` | Ano de detecção, limites inclusivos. |
| `--fonte` | exportação de 19/12/2026 | Shapefile dos alertas. |
| `--ti` | Silver territorial | GeoParquet das TIs. |
| `--silver-dir`, `--gold-dir` | `data/silver/alertas`, `data/gold/alertas` | Raiz das saídas. |

O período deve começar em 2019 ou depois (não há detecções anteriores na base) e não pode passar do ano da exportação, lido do nome do arquivo. Sem isso, anos sem cobertura apareceriam como "zero alertas". Cada combinação de parâmetros tem sua pasta, por exemplo `ti_1501_2019_2025_buffer_10000m`. Na etapa `gold`, repita os parâmetros usados na Silver.

## Metodologia

1. **Território:** exatamente um registro com o código pedido, com geometria válida.
2. **Zonas:** buffer no UTM do território (EPSG:32723 na TI 1501), levado a EPSG:4674. O entorno é o buffer menos a TI, sem sobreposição com o interior. É a mesma construção da PoC 004.
3. **Extração:** leitura do Shapefile filtrada pela caixa envolvente do buffer. Sem índice espacial, o GDAL percorre o arquivo inteiro, mas só materializa os candidatos.
4. **Padronização:** nomes e tipos; atributos originais preservados; geometrias como MultiPolygon, sem alterar limites.
5. **Área:** EPSG:6933 (equivalente). `area_informada_ha` é o valor da fonte; `area_calculada_ha` é a área geométrica do alerta inteiro; `area_intersectada_ha` é a parte dentro da zona. Indicadores usam só a última.
6. **Interseção:** exata, por zona. Partes lineares ou pontuais são descartadas, assim como áreas de até 1 m² (contato de borda ou ruído numérico).
7. **Sem dupla contagem:** união das interseções por zona (e por ano na série, por vetor na tabela de vetores).

| Indicador | Definição |
|---|---|
| Alertas distintos | Códigos diferentes com interseção na zona. |
| Interseções | Pares alerta × zona. |
| Área somada | Soma das áreas intersectadas. |
| Área sem sobreposição | Área da união. |
| Diferença por sobreposição | Somada menos união. |
| Área da zona com alertas (%) | União ÷ área da zona. |
| Alertas por 100 km² | Alertas distintos ÷ área da zona. |
| Dias até a publicação | `data_publicacao` − `data_deteccao` (média, mediana, mínimo, máximo). |

Um alerta que cruza o limite conta nas duas zonas. Por isso os alertas distintos do recorte (168) são menos que a soma das zonas (169). As uniões são feitas dentro de cada grupo: somar anos ou vetores pode superar a área sem sobreposição do período.

## Contratos

### Silver (`data/silver/alertas/<análise>/`)

| Arquivo | Conteúdo |
|---|---|
| `alertas_desmatamento.parquet` | GeoParquet, um alerta por linha, **somente os candidatos da caixa envolvente**, de todos os anos. |
| `relatorio_qualidade_alertas.json` | Escopo espacial (TI, buffer, bbox), feições nacionais, versão da fonte, regras, comparação das áreas, SHA-256 das fontes e da Silver. |

Colunas: `codigo_alerta`, `fontes_deteccao`, `bioma`, `estado`, `municipio`, `area_informada_ha`, `ano_deteccao`, `data_deteccao`, `data_imagem_anterior`, `data_imagem_posterior`, `data_publicacao`, `vetor_pressao`, `area_calculada_ha`, `versao_fonte`, `geometry`.

A Silver não representa a base nacional.

### Gold (`data/gold/alertas/<análise>/`)

| Arquivo | Grão |
|---|---|
| `intersecoes_alertas.parquet` | zona × alerta, com a geometria intersectada (EPSG:4674) |
| `zonas_analise.parquet` | zona, com área e geometria |
| `indicadores_alertas.parquet` | zona |
| `serie_anual_alertas.parquet` | zona × ano (grade completa; zero quando não há alerta) |
| `indicadores_vetor_pressao.parquet` | zona × vetor observado |
| `relatorio_execucao_alertas.json` | execução: parâmetros, contagens, indicadores, fontes |

Sem alertas, contagens e áreas são zero; média, mediana, máximo e intervalos são nulos.

### Qualidade

| Regra | Severidade |
|---|---|
| Geometrias presentes, válidas e não vazias (TV-DQ-001); tipos poligonais (TV-DQ-008) | ERROR |
| Identificador único (TV-DQ-002) e positivo (TV-AL-001) | ERROR |
| Identificador, ano, datas de detecção e publicação e área preenchidos (TV-DQ-003) | ERROR |
| CRS EPSG:4674 (TV-DQ-005) | ERROR |
| Ano igual ao da data de detecção (TV-AL-002) | ERROR |
| Área informada positiva (TV-DQ-004) | WARNING |
| Publicação não anterior à detecção (TV-AL-003); imagens em ordem (TV-AL-004) | WARNING |

As regras avaliam os candidatos do recorte, não a base inteira. Um recorte sem candidatos não reprova. Geometrias inválidas não são corrigidas: a execução para e nada é publicado. Na exportação analisada há 2 geometrias inválidas na base nacional, nenhuma nos candidatos do caso piloto.

Também interrompem a execução: arquivo que não é Shapefile, CRS ou colunas fora do contrato, parâmetros inválidos, Silver de outro recorte ou alterada, Silver territorial diferente da usada na Silver e falha de conservação de áreas ou contagens.

## Resultados de referência (29/12/2026)

268 candidatos espaciais, 260 no período, 168 alertas distintos, 169 interseções, 1 alerta nas duas zonas.

| Indicador | Interior | Entorno |
|---|---:|---:|
| Área da zona (ha) | 529.411,36 | 338.075,45 |
| Alertas | 56 | 113 |
| Área somada (ha) | 198,73 | 705,42 |
| Área sem sobreposição (ha) | 198,72 | 705,39 |
| Área média / mediana (ha) | 3,55 / 2,32 | 6,24 / 4,17 |
| Maior interseção (ha) | 19,53 | 41,93 |
| Área da zona com alertas | 0,038% | 0,209% |
| Alertas por 100 km² | 1,06 | 3,34 |
| Dias até a publicação (mediana) | 183 | 177 |

| Alertas por ano | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Interior | 22 | 15 | 2 | 6 | 6 | 2 | 3 |
| Entorno | 30 | 27 | 7 | 17 | 19 | 8 | 5 |

Vetor de pressão: agropecuária em todas as interseções, exceto uma no entorno (`ilegal_mining`). A área calculada difere da informada em no máximo 0,97%.

### Conferência com o notebook

O pipeline reproduz o notebook 06 nas duas casas decimais publicadas. O notebook **não é executável do início ao fim**: as células que criam `alertas`, `zonas` e `intersecoes` não existem mais. O cálculo foi reconstruído; EPSG:6933 recupera as saídas salvas (em UTM, o entorno daria 705,26 ha).

`tests/test_alertas_desmatamento_regressao.py` compara com `tests/referencias/`, com contagens exatas e 0,05 ha de tolerância. É pulado sem os dados locais ou com outra exportação, portanto **não roda na CI**.

## Desempenho

Computador Windows local, três execuções seguidas (arquivo já em cache do sistema):

| Etapa | Tempo |
|---|---:|
| SHA-256 das fontes (~1 GB) | 0,55 s |
| Silver | 2,0 s |
| Gold | 0,56 s |
| Total | 3,2 s (3,9 s na primeira execução da sessão) |

Pico de memória do processo: cerca de 440 MiB (113 MiB só com as bibliotecas). Saídas do caso piloto: cerca de 0,8 MB. Não foi medida uma execução com o disco frio.

## Limitações de interpretação

- **O entorno é geométrico.** A Gold mede, a cada execução, quanto dele está sobre outras TIs e quantas interseções caem ali (`sobreposicao_entorno` no relatório; partes menores que 1 ha por TI são ignoradas). No caso piloto: 27,1% do entorno sobre Alto Rio Guamá e Awá, com 48 das 113 interseções do entorno e 147,2 ha dentro delas. A comparação interior × entorno não isola o efeito da demarcação.
- A data de detecção não é necessariamente a data do desmatamento.
- O intervalo até a publicação não representa só o tempo de processamento da equipe.
- Ausência de alerta não comprova ausência de desmatamento.
- O vetor de pressão é classificação da fonte, não prova de causa; alerta não comprova ilegalidade.
- Anos recentes podem estar incompletos: alertas continuam sendo publicados (o intervalo chega a 1.159 dias no caso piloto). Uma queda recente não indica, por si só, redução.
- A série não é ajustada por mudanças nos sistemas de detecção ao longo dos anos.
- **Não comparar diretamente com a PoC 004:** ela mede troca de classe entre os mapas de 2000 e 2025; aqui são alertas detectados de 2019 em diante.
- Limite territorial atual aplicado a todos os anos.

## Dívidas técnicas

- Sem índice espacial, cada execução da Silver percorre os 552 mil registros. Para muitas TIs, convém converter a fonte uma única vez.
- A publicação é atômica por arquivo, não entre arquivos, e não há bloqueio contra execuções simultâneas.
- A aquisição do Shapefile é manual; o caminho padrão aponta para a exportação de 19/12/2026.
- Uma geometria inválida no recorte interrompe a análise; não há política de correção.
