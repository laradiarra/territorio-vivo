# Território Vivo — PoC 002: hidrografia territorial

Este pacote acrescenta o pipeline hidrográfico à PoC 001. Não substitui os módulos, testes, configurações ou bases que já existem no projeto.

## Aplicar no VS Code

Extraia o ZIP na raiz do repositório `territorio-vivo`, de modo que as novas pastas e arquivos se somem a `src/`, `tests/` e `docs/`. Não extraia dentro de `src`.

Com o ambiente virtual do projeto ativo, execute no PowerShell:

```powershell
python -m pip install -e ".[dev]"
python -m pytest -q -W error -rs
lint-imports
```

Nenhuma nova dependência precisa ser instalada separadamente. NumPy é disponibilizado pelas dependências geoespaciais existentes.

## Arquivos de entrada

A execução completa utiliza os dois arquivos locais abaixo.

```text
data/raw/ana/bho6/geoft_bho_trecho_drenagem.gpkg
data/silver/territorio/terras_indigenas.parquet
```

Caso ainda não exista a Silver da Funai, execute primeiro:

```powershell
python -m territorio_vivo.pipeline
```

## Executar

```powershell
python -m territorio_vivo.hidrografia
```

O console informa o progresso a cada aproximadamente 500 mil trechos. Aproveite a leitura em lotes; não tente carregar a BHO6 inteira num GeoDataFrame. Reserve espaço em disco para a nova Silver, os produtos Gold e temporários de uma execução. O tempo real depende do processador, da memória, do armazenamento e da complexidade das geometrias.

Se desejar dividir a execução em duas etapas:

```powershell
python -m territorio_vivo.hidrografia --etapa silver
python -m territorio_vivo.hidrografia --etapa gold
```

Use somente a segunda linha para recalcular o cruzamento quando a Silver de drenagem e a fonte hidrográfica não tiverem mudado. Se a RAM estiver pressionada, use `--batch-size 16384`. Para registrar o hash SHA-256 dos insumos, acrescente `--sha256`, que fará uma leitura adicional dos arquivos.

## Saídas

```text
data/silver/hidrografia/
    trechos_drenagem.parquet
    relatorio_qualidade_hidrografia.json
data/gold/hidrografia/
    hidrografia_territorial.parquet
    indicadores_hidrograficos.parquet
    nomenclaturas_hidrograficas.parquet
    relatorio_execucao_hidrografia.json
```

## Conferir o resultado no Jupyter

Na pasta `notebooks/`, abra um notebook ou uma célula nova:

```python
from pathlib import Path
import geopandas as gpd
import pandas as pd

BASE_DIR = Path.cwd().parent
GOLD = BASE_DIR / "data" / "gold" / "hidrografia"

indicadores = pd.read_parquet(GOLD / "indicadores_hidrograficos.parquet")
nomes = pd.read_parquet(GOLD / "nomenclaturas_hidrograficas.parquet")

display(indicadores.shape)
display(indicadores["status_hidrografia"].value_counts())
ti_y = indicadores.loc[indicadores["nome_ti"].str.contains("Yanomami", case=False, na=False)]
display(ti_y)
```

Para visualizar os trechos da Yanomami e seus rótulos:

```python
codigo = "50901"  # confirme na tabela ti_y
trechos = gpd.read_parquet(
    GOLD / "hidrografia_territorial.parquet",
    filters=[("codigo_ti", "==", codigo)],
)

display(nomes.loc[nomes["codigo_ti"] == codigo].sort_values("extensao_km", ascending=False))
if not trechos.empty:
    trechos.plot(figsize=(10, 8), color="#247A93", linewidth=0.3)
```

Os três produtos estão prontos para servir um painel. As tabelas de indicadores e de nomenclaturas são tabulares, e o detalhe territorial é geoespacial.

Consulte `docs/poc-002-hidrografia.md` para as responsabilidades de cada módulo, o dicionário de dados, os testes e as limitações.
