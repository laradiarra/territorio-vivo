# Arquitetura da PoC 001 — Território Vivo

**Data:** 27/12/2026 · **Escopo:** pipeline ETL dos dados poligonais de terras indígenas brasileiras

## Objetivo e fronteiras

Demonstrar que uma fonte geoespacial pública pode ser extraída, avaliada,
transformada e persistida em uma camada Silver reprodutível a partir do código.
Esta prova de conceito não inclui coleta remota automatizada, PostGIS, Gold,
indicadores multitemporais, dashboards ou monitoramento periódico.

## Arquitetura lógica

```mermaid
flowchart LR
    A[Raw] --> B[Extract]
    B --> C[Quality]
    C --> R[Relatório CSV]
    C --> D{Gate}
    D -->|Falha| X[Interromper]
    D -->|Aprovação| E[Transform]
    E --> F[Validação Silver]
    F --> G[GeoParquet]
    G --> H[Silver]
```

A função `run_pipeline()` orquestra as etapas. As regras de qualidade não
realizam transformações; as funções geométricas não conhecem a fonte nem o
destino de armazenamento.

## Módulos e contratos

| Módulo | Responsabilidade | Entrada → saída |
|---|---|---|
| config.py | Centraliza caminhos e configurações locais | constantes |
| ingestion/extract.py | Leitura vetorial com codificação configurável e verificação do formato Shapefile | caminho → GeoDataFrame |
| quality/results.py | Padronização de resultados de regras | metadados e contagens → dicionário |
| quality/rules.py | Regras genéricas de qualidade | dados e parâmetros → resultado |
| quality/territorio.py | Perfil das oito regras da Funai | GeoDataFrame → relatório |
| quality/report.py | Consolidação e resumo dos resultados | resultados → DataFrame / resumo |
| quality/gate.py | Aplica política de aprovação | relatório e regras exigidas → aprovação ou exceção |
| processing/geometry.py | Operações geodésicas e geométricas reutilizáveis | geometria → área ou MultiPolygon |
| processing/transform.py | Schema, tipos, áreas, flags, validação Silver | Raw → Silver GeoDataFrame |
| storage/geoparquet.py | Leitura, gravação e round-trip | GeoDataFrame ↔ arquivo |
| pipeline.py | Orquestra a execução, protege a fonte contra sobrescrita, registra logs e aplica o gate | caminhos → resumo |

## Contrato da camada Raw

Camada pública poligonal da Funai, Shapefile com EPSG:4674 (SIRGAS 2000),
codificação Windows-1252 e 19 colunas (18 atributos e geometria) na amostra
analisada. Os 668 registros são referência da extração utilizada, não uma
quantidade fixa esperada para futuras versões.

## Regras de qualidade

| ID | Dimensão | Regra | Severidade | Resultado de referência |
|---|---|---|---|---|
| TV-DQ-001 | Validade | Geometrias presentes, válidas e não vazias | ERROR | PASS |
| TV-DQ-002 | Unicidade | Códigos das TIs únicos | ERROR | PASS |
| TV-DQ-003 | Completude | Código e nome preenchidos | ERROR | PASS |
| TV-DQ-004 | Validade | Superfície numérica finita e positiva | WARNING | 7 violações |
| TV-DQ-005 | Consistência | CRS EPSG:4674 | ERROR | PASS |
| TV-DQ-006 | Completude | Data de atualização preenchida | WARNING | 142 violações |
| TV-DQ-007 | Validade | Data interpretável no formato dia/mês/ano | WARNING | PASS (526 avaliados) |
| TV-DQ-008 | Consistência | Polygon ou MultiPolygon | ERROR | PASS |

Regras ERROR exigem PASS. Regras WARNING podem ter PASS, WARNING ou
NOT_EVALUATED. Relatório vazio, ausência de regra exigida pelo perfil, identificadores duplicados ou combinações
de status não previstas também impedem a aprovação.

Severidade WARNING é uma decisão arquitetural desta PoC, não uma afirmação
de que a informação seja irrelevante. Uma data ausente, por exemplo, limita
análises temporais, sem necessariamente invalidar a geometria.

## Contrato da camada Silver

- **Identificação e contexto:** atributos da fonte renomeados, códigos e
  textos padronizados. Códigos preservados como texto.
- **Geometria:** EPSG:4674 preservado, todas as geometrias convertidas a
  MultiPolygon sem alteração dos limites.
- **Área:** cálculo geodésico no elipsoide GRS 1980 através do PyProj.
  A área em metros quadrados é dividida por 10.000 para obter hectares.
- **Comparações:** área calculada menos área informada; diferença relativa
  é calculada somente quando a área informada é finita e positiva.
- **Flags:** área zerada, divergência absoluta acima de 20%, outlier pelo
  limite superior de Tukey (Q3 + 1,5 × IQR), data ausente ou não interpretável.
  Flags dependentes de diferença relativa ficam nulas quando a comparação
  não é possível.
- **Rastreabilidade:** fonte, método de cálculo, instante UTC de processamento
  e versão do schema.
- **Persistência:** GeoParquet com compressão Zstandard, gravação temporária
  e validação de leitura antes da substituição do arquivo final.

O schema possui 32 colunas. A comparação assume que o campo de superfície
informada da fonte está em hectares; a confirmação específica no dicionário
oficial do arquivo continua pendente. Outliers não são automaticamente
erros nem devem substituir os valores originais.

## Qualidade de software

Os testes da PoC 001 cobrem funções geométricas, leitura, regras, consolidação de relatório, gate, transformação, armazenamento e
integração. Incluem cenários de falha: dados críticos inválidos interrompem
a operação e a publicação anterior é preservada.

O contrato de importação em pyproject.toml impede que o módulo de geometria
dependa das camadas de ingestão, qualidade, transformação, persistência ou
orquestração. Este contrato verifica uma fronteira específica e não prova
isoladamente a qualidade de toda a arquitetura.

O workflow de CI executa testes sintéticos e contrato de importação em
Linux e Windows com Python 3.12. O resultado da suíte completa do projeto
está no [README](../README.md#testes-e-arquitetura).

## Limitações e evolução

- Fonte fornecida localmente; sem coleta agendada ou histórico de snapshots.
- A saída é substituída por execução, mas o timestamp de processamento muda.
  Portanto, não se espera igualdade binária entre novas execuções.
- Relatório CSV corresponde à última avaliação; uma avaliação reprovada
  não substitui o GeoParquet anterior.
- A origem e a data efetiva da versão da fonte ainda não são mantidas em
  manifesto com checksum; a rastreabilidade atual é básica.
- Não há alerta automatizado, orquestrador externo ou banco PostGIS. Esses
  incrementos dependem de necessidades demonstradas.
- A camada Gold e a dashboard não fazem parte desta PoC; foram acrescentadas
  pela [PoC 002](poc-002-hidrografia.md).
- O pipeline não define áreas oficiais, limites legais, prioridades
  territoriais ou conclusões socioambientais sozinho.
