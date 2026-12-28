# Território Vivo

Plataforma de dados geoespaciais em desenvolvimento para monitorar transformações territoriais e pressões socioambientais a partir de fontes públicas.

> Projeto autoral e independente, desenvolvido para fins de estudo e portfólio. Utiliza fontes públicas, com atribuição e limitações documentadas. Não utiliza dados internos de instituições.

## Estado atual — PoC 001

O primeiro incremento técnico implementa um pipeline ETL de terras indígenas brasileiras a partir de uma base vetorial pública da Fundação Nacional dos Povos Indígenas (Funai).

A PoC automatiza a extração, avaliação da qualidade, transformação e persistência em GeoParquet, produzindo uma camada Silver padronizada, auditável e apta a subsidiar futuros cruzamentos territoriais. Não é ainda uma plataforma de monitoramento em produção.

### Resultados de referência

| Medida | Resultado |
|---|---:|
| Registros de entrada e saída | 668 |
| Colunas Silver | 32, incluindo geometria |
| Testes automatizados (execução local no Windows) | 147: 146 aprovados e 1 pulado |
| Regras de qualidade Raw | 8 |
| Regras aprovadas, avisos e falhas | 6 PASS · 2 WARNING · 0 FAIL |
| Superfícies informadas iguais a zero | 7 |
| Datas de atualização ausentes | 142 |
| Divergências relativas absolutas acima de 20% | 18 |
| Outliers pelo limite superior IQR | 97 |

Esses números correspondem à base analisada em dezembro de 2026, não necessariamente à versão atualmente publicada pela Funai. Divergências de área constituem sinais para investigação, não correções oficiais.

## Arquitetura da PoC

```mermaid
flowchart TD
    A[Raw: Shapefile Funai] --> B[Extração]
    B --> C[8 regras de qualidade]
    C --> D[Relatório CSV]
    C --> E{Quality Gate}
    E -->|Reprovado| F[Interrompe execução]
    E -->|Aprovado| G[Transformação Silver]
    G --> H[Validação pós-transformação]
    H --> I[Escrita temporária e round-trip]
    I --> J[Silver: GeoParquet]
```

A orquestração é realizada em `pipeline.py`. Consulte a [arquitetura detalhada](docs/arquitetura.md) e as [decisões técnicas](docs/decisoes/001-armazenamento-silver.md).

## Como executar

Requisitos: Python 3.12 ou superior (a CI foi configurada para Python 3.12).

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
```

Em Linux/macOS, a ativação correspondente é `source .venv/bin/activate`.

### Dados de entrada

Baixe a camada poligonal de terras indígenas na [página de dados geoespaciais da Funai](https://www.gov.br/funai/pt-br/atuacao/terras-indigenas/geoprocessamento-e-mapas/geprocessamento).

Extraia todos os componentes do Shapefile no diretório:

```text
data/raw/funai/tis_poligonais/
```

O arquivo de entrada esperado chama-se `tis_poligonais.shp`. Os arquivos originais e as saídas são mantidos localmente, não fazem parte dos arquivos necessários à CI.

### Executar o pipeline

```powershell
python -m territorio_vivo.pipeline
```

Saídas:

- `data/silver/territorio/terras_indigenas.parquet`: camada geoespacial Silver.
- `data/silver/territorio/relatorio_qualidade.csv`: resultado das oito regras Raw.

A camada Silver existente só é substituída após escrita e verificação do round-trip. O relatório de qualidade pode corresponder a uma execução reprovada mais recente do que o GeoParquet publicado.

### Verificar software e arquitetura

```powershell
python -m pytest -v -W error
lint-imports
```

Os testes de integração constroem dados sintéticos temporários, sem depender de acesso à base oficial. Um teste adicional processa a base da Funai quando ela está disponível localmente; caso contrário, é pulado. A CI está configurada para executar as verificações em Linux e Windows a cada push ou pull request direcionado à main.

## Visão de evolução

A PoC de terras indígenas prova a capacidade de preparar uma primeira fonte de informação territorial. A visão original do produto, que inclui o Cerrado/DF e entorno, permanece como referência de estudo. A ordem das fontes e recortes será refinada com os próximos incrementos.

O projeto pretende incorporar, progressivamente, informações sobre territórios indígenas, quilombolas e unidades de conservação, hidrografia, uso e cobertura da terra, biodiversidade e outros dados de contexto territorial. Posteriormente, cruzamentos espaciais, indicadores multitemporais e interfaces de consulta poderão apoiar atividades de monitoramento.

| Incremento | Entrega | Situação |
|---|---|---|
| PoC 001 | Fonte Funai, qualidade, Silver GeoParquet | Validada localmente |
| Próximo | Segunda fonte pública e integração espacial | Planejado |
| Futuro | Indicadores, atualização incremental e monitoramento | Planejado |
| Futuro | PostGIS, interface de consulta e relatórios | Planejado |

## Estrutura

```text
territorio-vivo/
├── .github/workflows/   # Integração contínua
├── config/              # Configurações de recortes (futuro)
├── data/                # Dados locais
├── docs/                # Visão, fontes, arquitetura e decisões
├── notebooks/           # Exploração inicial
├── src/territorio_vivo/
│   ├── config.py
│   ├── ingestion/
│   ├── quality/
│   ├── processing/
│   ├── storage/
│   └── pipeline.py
└── tests/
```

## Documentação

- [Visão do produto — documento original](docs/visao-do-produto.md)
- [Fontes de dados](docs/fontes-de-dados.md)
- [Arquitetura da PoC 001](docs/arquitetura.md)
- [PoC 002: hidrografia das terras indígenas](docs/poc-002-hidrografia.md)
- [Dashboard de hidrografia](dashboards/README.md)
- [Segurança e riscos residuais](docs/seguranca.md)
- [ADR 001: GeoParquet para a camada Silver](docs/decisoes/001-armazenamento-silver.md)
