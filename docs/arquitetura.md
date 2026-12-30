# Arquitetura — Território Vivo

## Visão da plataforma (PoCs 001 a 005)

**Atualizado em:** 29/12/2026

```mermaid
flowchart LR
    F[Raw: Funai] --> P1[PoC 001] --> ST[Silver territorial]
    A[Raw: ANA BHO6] --> P2[PoC 002]
    ST --> P2 --> SH[Silver drenagem] --> GH[Gold hidrografia]
    M[Raw: MapBiomas Água] --> P3[PoC 003] --> SA[Silver água]
    GH --> P3
    SA --> GA[Gold água]
    GH --> D[Dashboard]
    GA --> D
    ST --> D
    GC --> D
    C[Raw: MapBiomas cobertura] --> P4[PoC 004]
    ST --> P4 --> SC[Silver cobertura] --> GC[Gold cobertura]
    AL[Raw: MapBiomas Alerta] --> P5[PoC 005]
    ST --> P5 --> SL[Silver alertas] --> GL[Gold alertas] --> D
```

Os pipelines se comunicam somente por arquivos das camadas; nenhum importa outro.

| Componente compartilhado | Responsabilidade |
|---|---|
| `config.py` | Caminhos padrão das fontes e camadas. |
| `logs.py` | Formato de log das linhas de comando. |
| `quality/errors.py` | `QualityError`, violação de contrato de camada. |
| `quality/rules.py`, `report.py`, `gate.py` | Regras genéricas e Quality Gate (PoCs 001 e 005). |
| `ingestion/extract.py` | Leitura vetorial, com filtro por bounding box e conferência do Shapefile. |
| `processing/zonas.py` | Seleção da TI, zonas de interior e entorno, sobreposição do entorno com outras TIs e nome da análise (PoCs 004 e 005). |
| `storage/publish.py` | Proteção das fontes e substituição atômica. |
| `storage/execucao.py` | Publicação em lote de uma execução e hashes dos produtos (PoCs 002 a 005). |
| `storage/lineage.py` | Identificação das fontes, verificação de alteração e relatórios JSON. |
| `storage/geoparquet.py` | GeoParquet com verificação de leitura. |

Os contratos em `pyproject.toml` (`lint-imports`) verificam que a geometria não conhece o pipeline, que os pipelines são independentes e que os componentes compartilhados não os importam. Outros dois contratos fixam a ordem das camadas internas das PoCs 004 e 005.

| PoC | Execução | Etapas isoladas | Documentação |
|---|---|---|---|
| 001 | `python -m territorio_vivo.pipeline` | `validate_quality.py` (só qualidade Raw) | este documento |
| 002 | `python -m territorio_vivo.hidrografia` | `--etapa silver` / `gold` | [PoC 002](poc-002-hidrografia.md) |
| 003 | `python -m territorio_vivo.mapbiomas_agua` | `--etapa silver` / `gold` | [PoC 003](poc-003-agua.md) |
| 004 | `python -m territorio_vivo.cobertura_terra` | `--etapa silver` / `gold` | [PoC 004](poc-004-cobertura-terra.md) |
| 005 | `python -m territorio_vivo.alertas_desmatamento` | `--etapa silver` / `gold` | [PoC 005](poc-005-alertas.md) |

A publicação é atômica **por arquivo**. Não há transação entre arquivos nem bloqueio contra execuções simultâneas; o relatório final registra o SHA-256 de cada produto e a dashboard avisa quando não correspondem ([ADR 002](decisoes/002-publicacao-e-rastreabilidade.md)).

# Arquitetura da PoC 001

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
Os contratos das demais fronteiras estão na visão da plataforma, acima.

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
