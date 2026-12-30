# Território Vivo

Plataforma de dados geoespaciais em desenvolvimento para monitorar transformações territoriais e pressões socioambientais a partir de fontes públicas.

> Projeto autoral e independente, desenvolvido para estudo e portfólio. Utiliza fontes públicas, com atribuição e limitações documentadas. Não utiliza dados internos de instituições.

## Estado atual

O projeto tem cinco incrementos técnicos. A **PoC 001** prepara uma camada territorial de terras indígenas da Funai. A **PoC 002** processa a hidrografia da ANA e cruza os trechos com os polígonos das terras indígenas. A **PoC 003** acrescenta a série histórica de superfície de água do MapBiomas. A **PoC 004** analisa as mudanças de cobertura da terra em uma TI e no seu entorno. A **PoC 005** cruza os alertas de desmatamento do MapBiomas Alerta com a mesma TI e entorno, e encerra a primeira fase experimental. Essa fase passou por uma consolidação técnica em 29/12/2026 (reprodutibilidade, segurança, desempenho e consistência), sem novas funcionalidades analíticas.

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

### PoC 003 — superfície de água

A PoC 003 transforma a planilha do MapBiomas Água (Coleção 5) em uma série anual por TI (1985–2025) e calcula indicadores de variação, integrados à hidrografia da PoC 002.

| Medida | Resultado |
|---|---:|
| TIs com registro / sem registro | 583 / 85 |
| Registros da série anual Silver | 23.903 |
| TIs com redução / aumento entre 1985–1989 e 2021–2025 | 447 / 127 |
| Soma das superfícies mapeadas em 2025 | 7.379,3 km² |

“Sem registro” é diferente de superfície igual a zero. Totais somam TIs que podem se sobrepor. Veja a [documentação da PoC 003](docs/poc-003-agua.md).

### PoC 004 — uso e cobertura da terra

A PoC 004 cruza dois rasters do MapBiomas (Coleção 11, 2000 e 2025) com o limite de uma TI e um entorno de 10 km, e mede as transições entre classes. O incremento inicial cobre a TI Alto Turiaçu.

| Medida | Interior | Entorno |
|---|---:|---:|
| Área analisada (ha) | 529.411,84 | 338.071,10 |
| Área com classe alterada (ha) | 15.141,59 | 84.563,14 |
| Percentual com classe alterada | 2,86% | 25,01% |
| Formação Florestal → Pastagem (ha) | 8.733,18 | 53.179,01 |

“Classe mantida” não significa área preservada. Na versão territorial analisada, 27,1% do entorno está sobre as TIs Alto Rio Guamá e Awá (calculado pela Gold a cada execução). Veja a [documentação da PoC 004](docs/poc-004-cobertura-terra.md).

### PoC 005 — alertas de desmatamento

A PoC 005 extrai da base nacional de alertas (552.459 feições) só o recorte pedido e calcula as interseções exatas com o interior da TI e o entorno. Caso piloto: TI Alto Turiaçu, 10 km, 2019–2025, com 168 alertas distintos.

| Medida | Interior | Entorno |
|---|---:|---:|
| Alertas | 56 | 113 |
| Área sem sobreposição (ha) | 198,72 | 705,39 |
| Área da zona com alertas | 0,038% | 0,209% |

Do entorno, 27,1% está sobre outras TIs, onde há 48 das 113 interseções. Alerta não comprova ilegalidade, e a ausência dele não comprova ausência de desmatamento. Veja a [documentação da PoC 005](docs/poc-005-alertas.md).

### Testes e arquitetura

Na verificação local de 29/12/2026 (Windows, Python 3.15), **302 testes passaram e 5 foram pulados** por restrições para criação de links simbólicos. Em uma cópia limpa, sem `data/`, com Python 3.12, foram 299 aprovados e 8 pulados, tanto com as versões mais recentes das dependências quanto com os pisos declarados. Os cinco contratos de importação foram mantidos. A CI está configurada para Linux e Windows. Após a adoção do design system, em 30/12/2026, a verificação local passou a 307 testes aprovados e 5 pulados; depois da reorganização da navegação, no mesmo dia, a 316 aprovados e 5 pulados; com a interatividade analítica, a 332 aprovados e 5 pulados.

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

A orquestração da PoC 001 fica em `src/territorio_vivo/pipeline.py`; as PoCs 002 a 005 são executadas pelos pacotes `hidrografia/`, `mapbiomas_agua/`, `cobertura_terra/` e `alertas_desmatamento/`, independentes entre si. Consulte a [arquitetura](docs/arquitetura.md), a [documentação da PoC 002](docs/poc-002-hidrografia.md) e a [decisão de armazenamento Silver](docs/decisoes/001-armazenamento-silver.md).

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

### Executar a PoC 003

Baixe a planilha de superfície de água por Territórios Indígenas do MapBiomas Água (Coleção 5) e coloque-a em `data/raw/mapbiomas/agua/`, com o nome original. Depois de executar a PoC 002:

```powershell
python -m territorio_vivo.mapbiomas_agua
```

Saídas principais:

- `data/silver/mapbiomas/superficie_agua_anual_ti.parquet` e `relatorio_qualidade_superficie_agua.json`
- `data/gold/agua/superficie_agua_territorial_anual.parquet`
- `data/gold/agua/indicadores_agua_territorial.parquet`
- `data/gold/agua/relatorio_execucao_agua.json`

Cada etapa também pode ser executada isoladamente com `--etapa silver` ou `--etapa gold`.

### Executar a PoC 004

Coloque em `data/raw/mapbiomas/cobertura/` os recortes `alto_turiacu_cobertura_2000.tif` e `alto_turiacu_cobertura_2025.tif` (Coleção 11) e a legenda `legend_code_mapbiomas_brazil_collection_11.csv`. Depois de executar a PoC 001:

```powershell
python -m territorio_vivo.cobertura_terra
```

Saídas, na subpasta `ti_1501_2000_2025_buffer_10000m`:

- `data/silver/cobertura_terra/`: dimensão de classes, manifesto dos rasters e relatório de qualidade.
- `data/gold/cobertura_terra/`: cobertura anual, variações, transições, indicadores, GeoTIFF de mudanças e relatório de execução.

Use `--etapa silver` ou `--etapa gold` para uma etapa isolada. Território, anos, rasters e buffer são parametrizáveis (`--help`).

### Executar a PoC 005

Coloque em `data/raw/mapbiomas/alerta/` o Shapefile `alertas_publicados_BR_20261219-1207_plataforma` (todos os componentes). Depois de executar a PoC 001:

```powershell
python -m territorio_vivo.alertas_desmatamento
python -m territorio_vivo.alertas_desmatamento --distancia-km 5 --ano-inicial 2022 --ano-final 2025
```

As saídas ficam em `data/silver/alertas/` e `data/gold/alertas/`, em uma subpasta por análise (`ti_1501_2019_2025_buffer_10000m`). Território, período e entorno são parametrizáveis (`--help`).

### Abrir a dashboard

```powershell
python -m streamlit run dashboards/app.py
```

Execute na raiz do projeto, para que o tema de `.streamlit/config.toml` seja aplicado. Abra o endereço indicado no terminal, normalmente `http://localhost:8501`. A aparência segue o [design system](docs/design-system.md). A navegação lateral tem três grupos:

- **Explorar:** panorama nacional, consulta por terra indígena e comparação de até oito territórios.
- **Analisar:** recursos hídricos (nacional), uso e cobertura da terra e monitoramento ambiental (estudos piloto, PoCs 004 e 005).
- **Conhecer:** fontes e metodologia, qualidade dos dados e sobre o projeto.

As páginas são independentes: sem a PoC 003, a drenagem continua disponível; sem a PoC 002, as páginas de cobertura e de alertas continuam funcionando. Se os arquivos de uma análise não corresponderem ao relatório da execução, ou se os limites territoriais mudarem, a tela avisa. As tabelas podem ser exportadas em CSV.

Atualizar ou reiniciar a dashboard não executa o pipeline. Para detalhes de instalação e uso, consulte o [README da dashboard](dashboards/README.md).

### Notebooks

Os notebooks em `notebooks/` registram a exploração que antecedeu cada pipeline e não fazem parte da execução. Todos rodam do início ao fim em um kernel limpo, com os dados locais nos caminhos acima:

```powershell
python -m pip install -e ".[dashboard,notebook]"
python -m jupyter nbconvert --to notebook --execute notebooks/06_exploracao_alertas_desmatamento.ipynb --output-dir "$env:TEMP\notebooks"
```

Nos notebooks 01, 02, 04 e no auxiliar em `reports/side/`, algumas células haviam sido apagadas e foram reconstruídas (estão marcadas no código). As saídas gravadas neles são as da exploração original. O 02 lê a BHO6 e leva alguns minutos; o 01 grava sua saída experimental em `data/interim/notebooks/`, sem tocar na Silver do pipeline.

### Verificar software e arquitetura

```powershell
python -m pytest -q -W error -rs
lint-imports
```

Os testes de integração usam dados sintéticos e não dependem de acesso às bases oficiais. Os testes da dashboard são executados quando o extra `dashboard` está instalado. Um teste da PoC 001 também usa a base da Funai quando disponível localmente.

## Visão de evolução

A PoC 001 prepara uma primeira fonte territorial; a PoC 002 acrescenta hidrografia da ANA; a PoC 003, a série histórica de água. A visão original do produto inclui o Cerrado/DF e entorno e segue como referência para incrementos futuros.

| Incremento | Entrega | Situação |
|---|---|---|
| PoC 001 | Fonte Funai, qualidade e Silver GeoParquet | Implementada |
| PoC 002 | BHO6, cruzamento por TI, indicadores e dashboard | Implementada |
| PoC 003 | MapBiomas Água, série 1985–2025 e indicadores por TI | Implementada |
| PoC 004 | MapBiomas cobertura e uso, transições por TI e entorno | Implementada (TI Alto Turiaçu) |
| PoC 005 | MapBiomas Alerta, alertas por TI e entorno | Implementada (TI Alto Turiaçu); encerra a primeira fase |
| Consolidação da fase 1 | Publicação comum, sobreposição calculada, notebooks reproduzíveis, auditoria | Concluída (29/12/2026); **fase experimental encerrada** |
| Próximo | Design e apresentação profissional da dashboard e do portfólio | Planejado |
| Futuro | Novas fontes públicas e cruzamentos territoriais | Planejado |
| Futuro | Novos indicadores multitemporais e atualização incremental | Planejado |
| Futuro | Persistência PostGIS e novas interfaces de consulta | Planejado |

## Estrutura

```text
territorio-vivo/
├── .github/workflows/       # Integração contínua
├── dashboards/              # Dashboard Streamlit e instruções
├── data/                    # Dados locais, ignorados pelo Git
├── docs/                    # Visão, fontes, arquitetura e decisões
├── notebooks/               # Exploração que antecedeu os pipelines
├── src/territorio_vivo/
│   ├── ingestion/
│   ├── quality/
│   ├── processing/
│   ├── storage/
│   ├── hidrografia/         # Pipeline ANA BHO6 por TI
│   ├── mapbiomas_agua/      # Pipeline MapBiomas Água por TI
│   ├── cobertura_terra/     # Pipeline MapBiomas cobertura e uso
│   ├── alertas_desmatamento/ # Pipeline MapBiomas Alerta
│   ├── config.py
│   └── pipeline.py
└── tests/
```

## Documentação

- [Visão do produto — documento original](docs/visao-do-produto.md)
- [Fontes de dados](docs/fontes-de-dados.md)
- [Arquitetura](docs/arquitetura.md)
- [PoC 002: hidrografia das terras indígenas](docs/poc-002-hidrografia.md)
- [PoC 003: superfície de água](docs/poc-003-agua.md)
- [PoC 004: uso e cobertura da terra](docs/poc-004-cobertura-terra.md)
- [PoC 005: alertas de desmatamento](docs/poc-005-alertas.md)
- [Dashboard](dashboards/README.md)
- [Design system](docs/design-system.md)
- [Segurança e riscos residuais](docs/seguranca.md)
- [ADR 001: GeoParquet para a camada Silver](docs/decisoes/001-armazenamento-silver.md)
- [ADR 002: publicação em lote e rastreabilidade](docs/decisoes/002-publicacao-e-rastreabilidade.md)
- [ADR 003: arquitetura da informação da dashboard](docs/decisoes/003-arquitetura-da-informacao.md)
- [ADR 004: interatividade analítica da dashboard](docs/decisoes/004-interatividade-analitica.md)
