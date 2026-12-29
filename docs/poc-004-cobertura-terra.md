# PoC 004 — Dinâmica do uso e cobertura da terra

## Objetivo

Comparar a cobertura da terra mapeada pelo MapBiomas em dois anos, no interior de uma terra indígena e no seu entorno, e mostrar quais classes mudaram para quais. O incremento inicial é a TI Alto Turiaçu (1501), 2000 × 2025, com entorno experimental de 10 km.

Não mede desmatamento, degradação nem causa das mudanças. Não processa o país inteiro nem baixa dados do Google Earth Engine. Os resultados são exibidos na aba [Uso e cobertura da terra](../dashboards/README.md#uso-e-cobertura-da-terra) da dashboard.

## Arquitetura

```mermaid
flowchart LR
    R["Raw: 2 GeoTIFFs + legenda (Coleção 11)"] --> S["Silver: dimensão, manifesto, qualidade"]
    T["Silver territorial (PoC 001)"] --> S
    S --> G["Gold: cobertura, variação, transições, indicadores, mapa"]
    R --> G
    T --> G
```

| Arquivo | Responsabilidade |
|---|---|
| `cobertura_terra/contrato.py` | Parâmetros padrão, situações, categorias do mapa e nomes de arquivos. |
| `cobertura_terra/raster.py` | Grades, buffer, máscaras, área dos pixels, estatística zonal, transições e GeoTIFF. |
| `cobertura_terra/silver.py` | Seleção do território, legenda, inventário dos rasters, manifesto e qualidade. |
| `cobertura_terra/gold.py` | Tabelas, indicadores, mapa e conferências de conservação. |
| `cobertura_terra/pipeline.py` | Parâmetros, temporários, verificação das fontes e publicação. |
| `cobertura_terra/__main__.py` | Linha de comando. |

A ordem `__main__ → pipeline → gold → silver → raster → contrato` é verificada por `lint-imports`. A PoC 004 não importa os outros pipelines; da PoC 001 usa apenas o arquivo `terras_indigenas.parquet`.

Os GeoTIFFs originais **não são copiados** para a Silver: o manifesto os identifica por caminho e SHA-256, e a Gold os lê diretamente, depois de conferir que não mudaram.

## Aquisição dos rasters no Google Earth Engine

A aquisição é manual e acontece fora do pipeline. Parâmetros da exportação dos arquivos analisados:

| Item | Valor |
|---|---|
| Asset | `projects/mapbiomas-public/assets/brazil/lulc/collection11/mapbiomas_brazil_collection11_coverage_v3` |
| Bandas | `classification_2000` e `classification_2025`, um arquivo por ano |
| Área exportada (oeste, sul, leste, norte; EPSG:4326) | `-46.771037983875814, -3.3205308613380025, -45.74563173554652, -2.404362122282663` |
| Grade | transformação afim original do asset (`crsTransform`), sem reamostragem |
| Formato | GeoTIFF, banda única, int16 |
| NoData | `-9999` |

A área corresponde à caixa envolvente do entorno de 10 km da TI 1501. Como a grade original é preservada, os limites dos arquivos se ajustam para fora, em menos de um pixel, até as bordas dos pixels.

O roteiro abaixo reproduz esses parâmetros no Code Editor. É uma reconstrução para documentação: o script original não está versionado e este roteiro não foi executado nos testes do projeto.

```javascript
var ASSET = 'projects/mapbiomas-public/assets/brazil/lulc/collection11/' +
  'mapbiomas_brazil_collection11_coverage_v3';
var imagem = ee.Image(ASSET);

// [oeste, sul, leste, norte]
var regiao = ee.Geometry.Rectangle(
  [-46.771037983875814, -3.3205308613380025, -45.74563173554652, -2.404362122282663],
  'EPSG:4326', false);

[2000, 2025].forEach(function (ano) {
  var banda = imagem.select('classification_' + ano);
  banda.projection().evaluate(function (p) {
    Export.image.toDrive({
      image: banda.toInt16().unmask(-9999, false),
      description: 'alto_turiacu_cobertura_' + ano,
      fileNamePrefix: 'alto_turiacu_cobertura_' + ano,
      region: regiao,
      crs: p.crs,
      crsTransform: p.transform,  // transformação afim original; não use `scale`
      maxPixels: 1e9,
      fileFormat: 'GeoTIFF',
      formatOptions: {noData: -9999}
    });
  });
});
```

Para outra TI, buffer ou anos, ajuste a área, as bandas e os nomes. Salve os arquivos em `data/raw/mapbiomas/cobertura/` e execute o pipeline, que confere a compatibilidade das grades, o NoData, as classes e a cobertura da área de estudo. A legenda CSV é fornecida à parte.

## Execução

Pré-requisitos: Silver territorial (PoC 001) e, em `data/raw/mapbiomas/cobertura/`:

- `alto_turiacu_cobertura_2000.tif`
- `alto_turiacu_cobertura_2025.tif`
- `legend_code_mapbiomas_brazil_collection_11.csv`

```powershell
python -m territorio_vivo.cobertura_terra                  # Silver e Gold
python -m territorio_vivo.cobertura_terra --etapa silver   # só a Silver
python -m territorio_vivo.cobertura_terra --etapa gold     # só a Gold, com a Silver existente
```

| Opção | Padrão | Uso |
|---|---|---|
| `--codigo-ti` | `1501` | Código da Funai (somente dígitos). |
| `--ano-inicial`, `--ano-final` | `2000`, `2025` | Sem `--raster-*`, o ano escolhe o arquivo `alto_turiacu_cobertura_{ano}.tif`. |
| `--buffer-m` | `10000` | Largura do entorno, em metros. |
| `--raster-inicial`, `--raster-final` | ver acima | GeoTIFF de cada ano. **Obrigatórios na prática para outra TI.** |
| `--legenda`, `--ti` | caminhos do projeto | Legenda CSV e Silver territorial. |
| `--silver-dir`, `--gold-dir` | `data/silver/cobertura_terra`, `data/gold/cobertura_terra` | Raiz das saídas. |
| `--tolerancia-sem-dados` | `0` | Percentual máximo de NoData aceito na área de estudo. |

Cada combinação de parâmetros tem sua pasta (por exemplo, `ti_1501_2000_2025_buffer_10000m`). Ao usar `--etapa gold`, repita os parâmetros da etapa Silver.

O pipeline não verifica se o conteúdo de um GeoTIFF corresponde ao ano informado: os arquivos não trazem essa informação. Confira os caminhos quando usar `--raster-*`.

## Metodologia

1. **Território:** exatamente um registro com o código pedido, com geometria válida.
2. **CRS métrico:** UTM estimado para o território (`estimate_utm_crs`; EPSG:32723 na TI 1501).
3. **Entorno:** buffer no CRS métrico, reprojetado para o CRS dos rasters.
4. **Grades:** banda única, classes inteiras, NoData declarado, CRS geográfico, sem rotação; CRS, dimensões, resolução, transformação e limites idênticos entre os anos.
5. **Cobertura do recorte:** a extensão do raster precisa conter todo o buffer. Caso contrário, a execução para e informa o percentual fora e os lados que faltam.
6. **Máscaras:** um pixel pertence ao polígono quando o centro está dentro. Entorno = buffer menos interior, portanto sem sobreposição.
7. **Área:** cada pixel recebe a área geodésica da sua linha, calculada com PyProj no elipsoide do raster (cerca de 892,5 a 893,2 m² neste recorte). Não se assume 900 m².
8. **NoData:** excluído. Por padrão, qualquer NoData na área de estudo interrompe a execução; com `--tolerancia-sem-dados`, os pixels são excluídos e a área é registrada em `area_sem_dados_ha`.
9. **Cobertura anual:** usa os pixels válidos de cada ano.
10. **Transições, variações e indicadores:** usam apenas os pixels válidos **nos dois anos**, para comparar a mesma superfície. Sem NoData, coincidem com as diferenças da cobertura anual.

## Contratos

### Silver

| Arquivo | Conteúdo |
|---|---|
| `dim_classes_mapbiomas.parquet` | `classe_id` (int16), `nome_classe`, `nome_classe_en`, `cor`. |
| `manifesto_rasters.json` | Por ano: caminho, tamanho, data, SHA-256, CRS, dimensões, tipo, NoData, compressão, transformação e limites; identificação da legenda. |
| `relatorio_qualidade_cobertura.json` | Compatibilidade das grades, cobertura da área de estudo, pixels por classe do raster inteiro e NoData por zona. |

### Gold

| Arquivo | Grão | Principais campos |
|---|---|---|
| `cobertura_territorial_anual.parquet` | zona × ano × classe | `quantidade_pixels`, `area_ha`, `percentual_zona_mapeada`, `status_observacao` |
| `variacao_cobertura.parquet` | zona × classe | `area_inicial_ha`, `area_final_ha`, `variacao_ha`, `variacao_pct`, `status_observacao` |
| `transicoes_cobertura.parquet` | zona × origem × destino observados | `quantidade_pixels`, `area_ha`, `classe_mantida` |
| `indicadores_transformacao.parquet` | zona | `area_rasterizada_ha`, `area_analisada_ha`, `area_sem_dados_ha`, `area_alterada_ha`, `area_classe_mantida_ha`, `percentual_area_alterada` |
| `mudancas_cobertura.tif` | pixel, grade original | uint8, LZW, paleta embutida |
| `relatorio_execucao_cobertura.json` | execução | `run_id`, parâmetros, `colecao`, `classes` (nome e cor), indicadores, fontes com SHA-256 |

As classes das tabelas são as encontradas na área de estudo em algum dos anos, não as 33 da legenda.

| Situação | Significado | Área |
|---|---|---|
| `OBSERVADA` | Classe mapeada na zona. | valor |
| `AUSENTE_NA_ZONA` | Zona observada, classe não encontrada. | `0` |
| `SEM_DADOS` | Zona sem pixel válido. | nula |

`variacao_pct` é nula quando a área inicial é zero.

Códigos do GeoTIFF: `0` classe mantida; `1` Formação Florestal → Pastagem; `2` → Mosaico de usos; `3` Pastagem → Formação Florestal; `4` Formação Florestal → Mineração; `5` outras transições; `255` fora da área de estudo ou sem dados. "Formação Florestal" é só a classe 3; Floresta Alagável (6) entra em "outras".

**Reprovam a execução:** território ausente ou duplicado; arquivo que não é GeoTIFF; raster fora do contrato ou grades diferentes; recorte insuficiente; NoData acima da tolerância; classe fora da legenda (em qualquer ponto do raster); legenda inválida; rasters diferentes dos do manifesto; falha de conservação de pixels ou áreas.

## Rastreabilidade, segurança e publicação

- Cada execução gera um `run_id`, com data UTC, parâmetros e SHA-256 das fontes.
- As entradas são abertas somente para leitura. Destinos que coincidam com uma entrada são recusados.
- A assinatura TIFF é conferida antes de acionar o GDAL, que é restrito ao driver GTiff.
- As saídas são preparadas em temporários e publicadas apenas se tudo passar e as fontes não tiverem mudado. A substituição é atômica por arquivo, não entre arquivos; o relatório Gold é o último. Não execute duas publicações simultâneas no mesmo destino.
- Reexecuções com as mesmas fontes, no mesmo ambiente, produzem as mesmas tabelas e o mesmo GeoTIFF.

## Resultados de referência (dezembro de 2026)

| Indicador | Interior | Entorno |
|---|---:|---:|
| Área analisada (ha) | 529.411,84 | 338.071,10 |
| Área alterada (ha) | 15.141,59 | 84.563,14 |
| Área com classe mantida (ha) | 514.270,25 | 253.507,96 |
| Percentual com classe alterada | 2,86% | 25,01% |
| Formação Florestal → Pastagem (ha) | 8.733,18 | 53.179,01 |
| Formação Florestal → Mineração (ha) | — | 765,99 |
| Pastagem → Formação Florestal (ha) | 1.240,13 | 12.906,82 |

### Conferência com o notebook

O pipeline reproduz as saídas do notebook 05. Na reexecução do notebook (que calcula sem usar o pacote), a maior diferença para a Gold foi de 1,6 × 10⁻⁷ ha, por soma em ponto flutuante, e nenhum pixel diferiu no mapa de mudanças.

`tests/test_cobertura_terra_regressao.py` compara o pipeline com as referências de `tests/referencias/`, com tolerância de 1 ha (cerca de 11 pixels) e 0,01 ponto percentual. As referências têm duas casas decimais; a folga cobre diferenças de borda entre versões de PROJ/GEOS, mas não uma mudança de método. O teste é pulado sem os dados locais, portanto **não roda na CI**.

Divergências encontradas durante a implementação:

- O notebook original não era reproduzível: a célula que definia os caminhos dos rasters e as máscaras não existia mais. Ela foi reconstruída, e os números salvos foram recuperados exatamente.
- A área rasterizada do interior (529.411,84 ha) difere em 18,14 ha (0,003%) da área geodésica do polígono na Silver (529.393,70 ha), efeito esperado da inclusão pelo centro do pixel.

## Desempenho

Recorte de 3.805 × 3.401 pixels, em um computador Windows local: Silver cerca de 0,9 s, Gold cerca de 2,2 s, total cerca de 3,2 s (5 s na primeira execução). Os rasters inteiros são carregados em memória; recortes muito maiores exigiriam leitura por janelas.

## Limitações

- **O entorno não é uma área "fora de proteção".** Na versão territorial analisada (base da Funai de dezembro de 2026, [fontes de dados](fontes-de-dados.md)), uma verificação pontual encontrou cerca de 27% do entorno de 10 km da TI 1501 sobre as TIs Alto Rio Guamá e Awá. O pipeline e a dashboard **não calculam** essa sobreposição: o valor não acompanha mudanças nos limites, no buffer ou no território. A comparação interior × entorno não isola o efeito da demarcação.
- **Dois anos apenas.** "Classe mantida" não significa área preservada: mudanças intermediárias e revertidas não aparecem, e degradação sem troca de classe também não.
- **Erro de classificação.** Parte das transições pode ser ruído do mapeamento; não há validação de campo nem filtro temporal. Classes pequenas são as mais sensíveis.
- **Buffer experimental.** 10 km não é uma faixa legal; o resultado depende da largura escolhida.
- **Limite territorial atual** aplicado aos dois anos.
- **Aquisição não automatizada.** A exportação é manual, e o script original não está versionado.
- Os caminhos padrão valem apenas para o recorte do Alto Turiaçu.

## Fonte e atribuição

Projeto MapBiomas — Coleção 11 da Série Anual de Mapas de Cobertura e Uso da Terra do Brasil. A [página de downloads](https://brasil.mapbiomas.org/downloads/) declara os dados públicos, abertos e gratuitos mediante referência, sob CC BY 4.0 (consulta de 29/12/2026). Os nomes de classe seguem a legenda fornecida, sem correções.
