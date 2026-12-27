# Fontes de dados

Cada fonte só entra no projeto depois de verificados: forma de acesso, formato, frequência de atualização e licença de uso. Esta tabela é atualizada a cada verificação.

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

