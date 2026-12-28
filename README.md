# Território Vivo

Plataforma de dados geoespaciais em desenvolvimento para monitorar transformações territoriais e pressões socioambientais a partir de fontes públicas.

> Projeto autoral e independente, desenvolvido para estudo e portfólio. Utiliza fontes públicas, com atribuição e limitações documentadas. Não utiliza dados internos de instituições.

## Estado atual

O projeto tem dois incrementos técnicos. A **PoC 001** prepara uma camada territorial de terras indígenas da Funai. A **PoC 002** processa a hidrografia da ANA e cruza os trechos com os polígonos das terras indígenas.

### PoC 001 — terras indígenas

O pipeline automatiza extração, avaliação da qualidade, transformação e persistência em GeoParquet. Produz uma camada Silver padronizada, auditável e apta a subsidiar cruzamentos territoriais. Ainda não é uma plataforma de monitoramento em produção.

Resultados de referência da base analisada em dezembro de 2026:

| Medida | Resultado |
|---|---:|
| Registros de entrada e saída | 668 |
| Colunas Silver, incluindo geometria | 32 |
| Regras de qualidade Raw | 8 |
| Regras aprovadas, avisos e falhas | 6 PASS · 2 WARNING · 0 FAIL |
| Superfícies informadas iguais a zero | 7 |
| Datas de atualização ausentes | 142 |
| Divergências relativas absolutas acima de 20% | 18 |
| Outliers pelo limite superior IQR | 97 |

Esses números descrevem a versão analisada em dezembro de 2026 e podem mudar com atualizações da Funai. Divergências de área são sinais para investigação, não correções oficiais.

### PoC 002 — hidrografia territorial

A PoC 002 lê a BHO6 da ANA em lotes, normaliza e valida os trechos na Silver, recorta a drenagem pelos limites das TIs e gera indicadores e nomenclaturas na Gold. A dashboard Streamlit permite consultar cada TI, comparar territórios, explorar a cobertura nacional e exportar tabelas em CSV.

Resultados de referência da execução local:

| Medida | Resultado |
|---|---:|
| Trechos BHO6 processados | 5.503.393 |
| Feições classificadas como linha de costa | 3.126 |
| TIs avaliadas | 668 |
| TIs com trechos lineares encontrados | 650 |
| TIs sem trecho linear encontrado | 18 |
| TIs com drenagem nomeada | 556 |
| Pares TI/trecho na Gold | 329.921 |
| Pares TI/rótulo na Gold | 4.938 |
| Extensão somada por TI | 713.960,7 km |
| Trechos com rótulo após normalização da Silver | 1.350.772 (24,5%) |

A extensão é somada por TI; trechos em limites compartilhados ou territórios sobrepostos podem aparecer mais de uma vez. “Sem trecho linear encontrado” não comprova ausência de rios ou de água. Rótulos não correspondem necessariamente a rios únicos.

### Testes e arquitetura

Na verificação local registrada após a revisão da PoC 002, **194 testes passaram e 5 foram pulados**. Os pulos ocorreram por restrições do Windows para criação de links simbólicos. A CI executa as verificações em Linux e Windows, inclusive os testes da dashboard.

A arquitetura da PoC 001:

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

A arquitetura da PoC 002:

```mermaid
flowchart LR
    A[Raw: BHO6 ANA] --> B[Silver: leitura em lotes e qualidade]
    C[Silver territorial Funai] --> D[Gold: recorte por TI]
    B --> D
    D --> E[Indicadores, rótulos e trechos]
    E --> F[Dashboard e CSV]
```

A orquestração da PoC 001 fica em `src/territorio_vivo/pipeline.py`; a PoC 002 é executada pelo pacote `src/territorio_vivo/hidrografia/`. Consulte a [arquitetura da PoC 001](docs/arquitetura.md), a [documentação da PoC 002](docs/poc-002-hidrografia.md) e a [decisão de armazenamento Silver](docs/decisoes/001-armazenamento-silver.md).

## Como executar

Requisitos: Python 3.12 ou superior. A CI está configurada para Python 3.12.

Na raiz do repositório, crie e ative o ambiente virtual e instale as dependências de desenvolvimento e da dashboard:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev,dashboard]"
```

Em Linux/macOS, ative o ambiente com `source .venv/bin/activate`.

### Dados de entrada

Baixe a camada poligonal de terras indígenas na [página de dados geoespaciais da Funai](https://www.gov.br/funai/pt-br/atuacao/terras-indigenas/geoprocessamento-e-mapas/geprocessamento). Extraia todos os componentes do Shapefile em:

```text
data/raw/funai/tis_poligonais/
```

O arquivo esperado é `tis_poligonais.shp`.

Baixe a camada de trechos de drenagem na [página da BHO6 no catálogo da ANA](https://metadados.snirh.gov.br/geonetwork/srv/api/records/32e309da-a8c1-443f-90ac-0cd79ce6a33d) e coloque o GeoPackage em:

```text
data/raw/ana/bho6/geoft_bho_trecho_drenagem.gpkg
```

Os dados brutos e os produtos gerados ficam localmente e não são necessários para a CI.

### Executar a PoC 001

```powershell
python -m territorio_vivo.pipeline
```

Saídas principais:

- `data/silver/territorio/terras_indigenas.parquet`: camada geoespacial Silver.
- `data/silver/territorio/relatorio_qualidade.csv`: resultado das oito regras Raw.

A camada Silver só é substituída depois da escrita e da verificação de round-trip. O relatório pode corresponder a uma execução reprovada mais recente do que o GeoParquet publicado.

### Executar a PoC 002

Se a Silver territorial ainda não existir, execute primeiro a PoC 001. Depois:

```powershell
python -m territorio_vivo.hidrografia
```

Saídas principais:

- `data/silver/hidrografia/trechos_drenagem.parquet`
- `data/silver/hidrografia/relatorio_qualidade_hidrografia.json`
- `data/gold/hidrografia/hidrografia_territorial.parquet`
- `data/gold/hidrografia/indicadores_hidrograficos.parquet`
- `data/gold/hidrografia/nomenclaturas_hidrograficas.parquet`
- `data/gold/hidrografia/relatorio_execucao_hidrografia.json`

A BHO6 tem aproximadamente 4 GB e a Silver de drenagem pode ultrapassar 2 GB. Reserve espaço livre para arquivos temporários. O pipeline processa em lotes; tempo e espaço necessários variam conforme o computador e as geometrias.

### Abrir a dashboard

```powershell
python -m streamlit run dashboards/app_hidrografia.py
```

Abra o endereço indicado no terminal, normalmente `http://localhost:8501`. A dashboard oferece:

- **Panorama nacional:** TIs com e sem trechos lineares encontrados, lista de TIs sem trecho e territórios com maior extensão mapeada.
- **Visão territorial:** indicadores, mapa, nomenclaturas e trechos da TI selecionada. Informe o `cotrecho` para aproximar e destacar um segmento no mapa.
- **Comparação entre TIs:** comparação de até oito territórios.
- **Qualidade dos dados:** cobertura nominal e ressalvas da ingestão.
- **Exportação:** CSV dos indicadores, trechos e nomenclaturas.

Atualizar ou reiniciar a dashboard não executa o pipeline. Para detalhes de instalação e uso, consulte o [README da dashboard](dashboards/README.md).

### Verificar software e arquitetura

```powershell
python -m pytest -q -W error -rs
lint-imports
```

Os testes de integração usam dados sintéticos e não dependem de acesso às bases oficiais. Os testes da dashboard são executados quando o extra `dashboard` está instalado. Um teste da PoC 001 também usa a base da Funai quando disponível localmente.

## Visão de evolução

A PoC 001 prepara uma primeira fonte territorial; a PoC 002 acrescenta hidrografia da ANA. A visão original do produto inclui o Cerrado/DF e entorno e segue como referência para incrementos futuros.

| Incremento | Entrega | Situação |
|---|---|---|
| PoC 001 | Fonte Funai, qualidade e Silver GeoParquet | Implementada |
| PoC 002 | BHO6, cruzamento por TI, indicadores e dashboard | Implementada |
| Próximo | Novas fontes públicas e cruzamentos territoriais | Planejado |
| Futuro | Indicadores multitemporais e atualização incremental | Planejado |
| Futuro | Persistência PostGIS e novas interfaces de consulta | Planejado |

## Estrutura

```text
territorio-vivo/
├── .github/workflows/       # Integração contínua
├── config/                  # Configurações de recortes
├── dashboards/              # Dashboard Streamlit e instruções
├── data/                    # Dados locais, ignorados pelo Git
├── docs/                    # Visão, fontes, arquitetura e decisões
├── notebooks/               # Exploração inicial
├── src/territorio_vivo/
│   ├── ingestion/
│   ├── quality/
│   ├── processing/
│   ├── storage/
│   ├── hidrografia/         # Pipeline ANA BHO6 por TI
│   ├── config.py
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
