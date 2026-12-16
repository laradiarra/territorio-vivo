# Território Vivo

Plataforma de dados geoespaciais para monitorar transformações territoriais e pressões socioambientais a partir de fontes públicas.

> **Sobre este projeto**
> Projeto autoral e independente, desenvolvido para fins de estudo e portfólio. Usa exclusivamente dados públicos, citados em [`docs/fontes-de-dados.md`](docs/fontes-de-dados.md). Não contém dados, código ou configurações de nenhuma instituição.

🚧 **Status:** em construção. Versão atual: planejamento da v0.1.

## O problema

Informações sobre território e meio ambiente estão espalhadas entre instituições, plataformas e formatos diferentes. Para entender o que está acontecendo num lugar (quanto de vegetação nativa foi convertida, onde há focos de calor, que atividades avançam sobre áreas protegidas), é preciso baixar várias bases, tratar cada uma e cruzá-las manualmente.

O Território Vivo automatiza esse trabalho: coleta as fontes, valida, armazena em um banco geográfico e calcula indicadores que podem ser acompanhados ao longo do tempo.

## Primeiro recorte: Cerrado no Distrito Federal e entorno

O Cerrado sofre uma pressão difusa e contínua, com menos visibilidade do que a Amazônia. O primeiro território monitorado é o Distrito Federal e seu entorno (RIDE-DF). A arquitetura é pensada para receber outros recortes depois, cada um definido em `config/recortes/`.

## Perguntas que a plataforma pretende responder

- Quanto de vegetação nativa foi convertida em cada município, ano a ano?
- Como evoluíram os focos de calor dentro e no entorno das unidades de conservação?
- Quais áreas concentram mais de um tipo de pressão ao mesmo tempo?
- Como a proximidade de rodovias se relaciona com a transformação do território?

## Arquitetura

```
Fontes públicas (INPE, MapBiomas, IBGE, ANM, OpenStreetMap…)
        │
        ▼
INGESTÃO           Python · APIs · arquivos geoespaciais
        │
        ▼
QUALIDADE          validação · deduplicação · consistência espacial
        │
        ▼
ARMAZENAMENTO      PostgreSQL · PostGIS · GeoParquet
        │
        ▼
PROCESSAMENTO      interseções · buffers · cálculo de área
        │
        ▼
INDICADORES        transformação · focos de calor · índice de pressão
        │
        ▼
VISUALIZAÇÃO       mapas · painel · relatórios
```

## Versões

| Versão | Entrega | Status |
|---|---|---|
| v0.1 | Uma fonte pública ponta a ponta: extração, validação e carga no PostGIS | Planejada |
| v0.2 | Segunda fonte, modelagem integrada e atualização incremental | Planejada |
| v0.3 | Cruzamentos espaciais, primeiros indicadores e mapas temáticos | Planejada |
| v0.4 | Análise multitemporal com produtos derivados de satélite | Planejada |
| v0.5 | Automação, testes, logging, monitoramento e recuperação de falhas | Planejada |
| v1.0 | Interface de consulta, visualizações e relatórios periódicos | Planejada |

## Estrutura do repositório

```
territorio-vivo/
├── config/recortes/        # definição de cada território monitorado
├── data/                   # dados locais (fora do git)
├── docs/                   # visão, arquitetura, fontes e decisões
├── sql/                    # schemas, tabelas e views do PostGIS
├── src/territorio_vivo/
│   ├── ingestion/          # um módulo por fonte
│   ├── quality/            # validações
│   ├── storage/            # leitura e gravação no PostGIS
│   ├── processing/         # operações espaciais
│   ├── indicators/         # métricas e índices
│   └── utils/
├── notebooks/              # exploração das fontes
├── dashboards/
└── tests/
```

## Tecnologias

Python · GeoPandas · PostgreSQL · PostGIS · GeoParquet · SQL · QGIS

Outras ferramentas serão escolhidas conforme as versões avançam e registradas em `docs/decisoes/`.

## Projetos relacionados

- [geodata-toolkit](https://github.com/SEU-USUARIO/geodata-toolkit): biblioteca de conversão e validação de coordenadas usada por este projeto.

## Documentação

- [Visão do produto](docs/visao-do-produto.md)
- [Fontes de dados](docs/fontes-de-dados.md)

## Autora

Lara Diarra
