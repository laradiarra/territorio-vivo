# ADR 001 — GeoParquet para a camada Silver

**Status:** adotado na PoC 001  
**Data:** 27/12/2026

## Contexto

A primeira prova de conceito precisa persistir 668 feições poligonais,
atributos normalizados e metadados espaciais, sem introduzir infraestrutura
de banco de dados antes de demonstrar a viabilidade das transformações.

## Alternativas

- Shapefile: ampla interoperabilidade, mas limitações de nomes de colunas
  e tipos de atributo, além de múltiplos arquivos associados.
- GeoPackage: formato geoespacial portátil baseado em SQLite.
- GeoParquet: armazenamento colunar de atributos, geometria e referência espacial.
- PostGIS: banco espacial com consultas SQL, índices, relacionamentos e
  recursos adequados a uma aplicação com diversas fontes e usuários.

## Decisão

Utilizar GeoParquet com Zstandard na camada Silver da PoC, gravado via
GeoPandas/PyArrow. O módulo de persistência permanece isolado das operações
geométricas e das regras de negócio.

## Evidência empírica

Benchmark do notebook, referente à camada explorada em dezembro de 2026:

| Compressão | Tamanho (MiB) | Escrita (s) | Leitura (s) |
|---|---:|---:|---:|
| Snappy | 27,7153 | 0,2217 | 0,0920 |
| Gzip | 21,2556 | 2,1976 | 0,2105 |
| Zstandard | 25,1174 | 0,2360 | 0,1342 |

Zstandard oferece, nesta medição pontual, um equilíbrio entre compactação
e tempo de escrita. Os tempos não representam um benchmark generalizável.

A execução de referência em Linux reproduziu aproximadamente 25,12 MiB
e validou a leitura do arquivo antes da publicação. A PoC também executou
com sucesso no ambiente Windows da autora.

## Consequências

- Persistência local simples, sem servidor de banco.
- Preservação dos atributos, geometrias e CRS no round-trip.
- O arquivo anterior é mantido quando a escrita ou validação falha.
- Acesso concorrente, histórico versionado, consultas relacionais e
  publicação de serviços ainda não são atendidos por esta solução.
- PostGIS poderá ser incorporado posteriormente, quando esses requisitos
  forem necessários. A separação dos módulos reduz o impacto da mudança.
