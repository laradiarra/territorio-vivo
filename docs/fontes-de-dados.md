# Fontes de dados

Cada fonte só entra no projeto depois de verificados: forma de acesso, formato, frequência de atualização e licença de uso. Esta tabela é atualizada a cada verificação.

A tabela abaixo lista as **candidatas** da visão original. As fontes efetivamente usadas pelas PoCs estão descritas nas seções seguintes e na documentação de cada PoC.

| Fonte | Dado | Versão prevista | Acesso e formato | Licença | Status |
|---|---|---|---|---|---|
| INPE — PRODES Cerrado | Desmatamento anual | v0.1 ou v0.2 | A verificar | A verificar | Candidata |
| INPE — Programa Queimadas | Focos de calor | v0.1 ou v0.2 | A verificar | A verificar | Candidata |
| IBGE | Limites municipais e da RIDE-DF | v0.2 | A verificar | A verificar | Candidata |
| MMA — CNUC | Limites de unidades de conservação | v0.2 | A verificar | A verificar | Candidata |
| OpenStreetMap | Rodovias | v0.3 | A verificar | ODbL (exige atribuição) | Candidata |
| MapBiomas | Estatísticas de uso e cobertura da terra | v0.3 | A verificar | A verificar | Candidata |
| ANM — SIGMINE | Processos minerários | v0.3 | A verificar | A verificar | Candidata |
| INPE — DETER | Alertas de desmatamento | Posterior | A verificar | A verificar | Candidata |

## O que registrar para cada fonte

- Instituição responsável e link oficial
- Forma de acesso (API, download, serviço de mapas)
- Formato (CSV, shapefile, GeoJSON, GeoPackage, raster)
- Sistema de referência de coordenadas
- Frequência de atualização e data da última versão usada
- Licença e exigência de atribuição
- Limitações conhecidas (cobertura, escala, atraso de publicação)


## Fonte implementada — PoC 002: trechos de drenagem (BHO6)

| Campo | Registro |
|---|---|
| Instituição | Agência Nacional de Águas e Saneamento Básico (ANA) |
| Acesso | [Registro da BHO6 no catálogo de metadados](https://metadados.snirh.gov.br/geonetwork/srv/api/records/32e309da-a8c1-443f-90ac-0cd79ce6a33d) · [download direto do GeoPackage](https://metadados.snirh.gov.br/files/32e309da-a8c1-443f-90ac-0cd79ce6a33d/geoft_bho_trecho_drenagem.gpkg) |
| Formato utilizado | GeoPackage (`geoft_bho_trecho_drenagem.gpkg`, cerca de 4 GB) |
| CRS observado | SIRGAS 2000 — EPSG:4674 |
| Versão | 6.2.4 no catálogo; `bho_v_06_02_04`, de 11/10/2022, no campo `dsversao` da maioria dos trechos |
| Referência da análise | Dezembro de 2026 |
| Frequência declarada no catálogo | Contínua |
| Licença e atribuição | O catálogo informa “O acesso ao dado é livre”, sem indicar uma licença formal. O projeto cita a ANA como fonte. |
| SHA-256 do arquivo analisado | Não registrado; pode ser obtido com a opção `--sha256` do pipeline |
| Status | PoC implementada e validada localmente |

O arquivo analisado contém 5.503.393 feições, das quais 3.126 são linhas de costa.
Cerca de 75% dos trechos não têm nome na fonte. As demais limitações estão na
[documentação da PoC 002](poc-002-hidrografia.md#limitações-analíticas).

Referência oficial consultada em 27/12/2026:
- [Base Hidrográfica Ottocodificada Multiescalas 6 (BHO 6)](https://metadados.snirh.gov.br/geonetwork/srv/api/records/32e309da-a8c1-443f-90ac-0cd79ce6a33d)

## Fonte implementada — PoC 005: alertas de desmatamento

| Campo | Registro |
|---|---|
| Instituição | Projeto MapBiomas — MapBiomas Alerta |
| Acesso | [Plataforma MapBiomas Alerta](https://alerta.mapbiomas.org/); download manual |
| Formato utilizado | Shapefile (`.shp` de 844 MB) e dicionário `colunas.csv` |
| CRS observado | SIRGAS 2000 — EPSG:4674; codificação UTF-8 |
| Versão | Exportação de 19/12/2026 às 12:07 (carimbo no nome do arquivo); 552.459 feições; detecções de 2019 a setembro de 2026 |
| Licença e atribuição | CC BY 4.0, com citação no formato dos [termos de uso](https://alerta.mapbiomas.org/termos-de-uso/) (consulta de 29/12/2026) |
| SHA-256 | Registrado em cada relatório de execução |
| Status | PoC implementada e validada localmente |

Limitações da fonte na [documentação da PoC 005](poc-005-alertas.md#limitações-de-interpretação).

## Fonte implementada — PoC 004: cobertura e uso da terra

| Campo | Registro |
|---|---|
| Instituição | Projeto MapBiomas |
| Acesso | Exportação manual no Google Earth Engine; [procedimento](poc-004-cobertura-terra.md#aquisição-dos-rasters-no-google-earth-engine) |
| Asset e bandas | `projects/mapbiomas-public/assets/brazil/lulc/collection11/mapbiomas_brazil_collection11_coverage_v3`; `classification_2000` e `classification_2025` |
| Formato utilizado | GeoTIFF int16, banda única, LZW, NoData −9999; legenda CSV |
| CRS observado | WGS 84 — EPSG:4326 |
| Versão | Coleção 11; anos 2000 e 2025; recorte da TI Alto Turiaçu e entorno |
| Licença e atribuição | CC BY 4.0, mediante referência ao Projeto MapBiomas ([downloads](https://brasil.mapbiomas.org/downloads/), consulta de 29/12/2026) |
| SHA-256 | Registrado no manifesto e nos relatórios de execução |
| Status | PoC implementada e validada localmente |

## Fonte implementada — PoC 003: superfície de água

| Campo | Registro |
|---|---|
| Instituição | Projeto MapBiomas |
| Acesso | [Plataforma MapBiomas Brasil](https://plataforma.brasil.mapbiomas.org/) |
| Formato utilizado | Planilha `.xlsm` por Territórios Indígenas, aba `WATER_SURFACE` |
| Versão | Coleção 5; anos de 1985 a 2025; a planilha se identifica como "Versão 1, outubro 2026" |
| Unidade | Hectares de superfície de água por ano |
| Atribuição | A planilha declara os dados públicos e gratuitos mediante citação da fonte |
| SHA-256 | Registrado em cada relatório de execução |
| Status | PoC implementada e validada localmente |

## Fonte implementada — PoC 001: terras indígenas poligonais

| Campo | Registro |
|---|---|
| Instituição | Fundação Nacional dos Povos Indígenas (Funai), Coordenação-Geral de Geoprocessamento (CGGEO) |
| Acesso | [Download de dados geoespaciais](https://www.gov.br/funai/pt-br/atuacao/terras-indigenas/geoprocessamento-e-mapas/geprocessamento) |
| Formato utilizado | Shapefile poligonal (`tis_poligonais.zip`) |
| CRS observado | SIRGAS 2000 — EPSG:4674 |
| Codificação utilizada | Windows-1252 |
| Referência da análise | Dezembro de 2026; data exata da versão publicada não registrada |
| Frequência declarada no portal | Mensal |
| Atribuição | Funai. O portal permite reprodução mediante citação da fonte, ressalvadas exceções específicas e conteúdo de terceiros. |
| SHA-256 do ZIP analisado | `74ed29bc5b342c582a4c02260aaea18381796e3a8378eff693b178c8e343facb` |
| Status | PoC implementada e validada localmente |

O arquivo analisado contém 668 feições; a quantidade poderá variar em versões
posteriores. Foram observadas superfícies iguais a zero e datas de atualização
ausentes. A unidade do campo `superficie` é tratada como hectare na PoC,
mas a confirmação específica no dicionário de dados da camada segue pendente.
A data de atualização de cada feição não equivale à data de publicação do arquivo.

Referências oficiais consultadas em 27/12/2026:
- [Dados geoespaciais e mapas da Funai](https://www.gov.br/funai/pt-br/atuacao/terras-indigenas/geoprocessamento-e-mapas/)
- [Download e termos de uso dos dados](https://www.gov.br/funai/pt-br/atuacao/terras-indigenas/geoprocessamento-e-mapas/geprocessamento)
- [GeoServer da Funai](https://www.gov.br/funai/pt-br/atuacao/terras-indigenas/geoprocessamento-e-mapas/geoserver-funai)

