# PoC 002 — Hidrografia das terras indígenas

## Objetivo

Construir produtos de dados que permitam consultar a rede de drenagem mapeada em cada terra indígena, seus nomes conhecidos, localização, extensão dentro dos limites territoriais e densidade da rede. A camada Gold mantém todas as TIs da fonte, inclusive as que não têm interseção linear com a hidrografia.

## Arquitetura

```mermaid
flowchart LR
    A["Raw: ANA — BHO6"] --> B["Leitura em lotes e Quality Gate"]
    B --> C["Silver: trechos de drenagem"]
    T["Silver: TIs — Funai (PoC 001)"] --> D["Índice espacial e recorte"]
    C --> D
    D --> E["Gold: detalhe espacial"]
    E --> F["Gold: indicadores por TI"]
    E --> G["Gold: rótulos por TI"]
```

| Arquivo | Responsabilidade |
|---|---|
| `hidrografia/__init__.py` | Identifica o pacote Python do segundo incremento. |
| `hidrografia/io.py` | Protege os caminhos de entrada e saída; cria metadados GeoParquet e temporários de publicação. |
| `hidrografia/silver.py` | Lê a camada ANA em lotes Arrow, normaliza atributos, valida registros, grava e verifica a Silver. |
| `hidrografia/gold.py` | Valida as entradas, faz o cruzamento espacial com as TIs, recalcula comprimentos e agrega indicadores. |
| `hidrografia/pipeline.py` | Coordena as duas etapas e seus relatórios, registra a execução e prepara os destinos. |
| `hidrografia/__main__.py` | Expõe a execução via terminal, sem introduzir regras de negócio. |

É uma extensão da estrutura da PoC 001, separada porque o fluxo de dados nacionais exige operações em lotes, diferentes do fluxo poligonal de pequeno volume. As duas PoCs compartilham a configuração de raiz e a Silver territorial. O pipeline não altera a Silver territorial.

## Fontes e decisões

- **ANA — Base Hidrográfica Ottocodificada Multiescalas (BHO6)**, camada de trechos de drenagem, GeoPackage, EPSG:4674. Na exploração da cópia do projeto, havia 5.503.393 feições. O pipeline não fixa essa quantidade; ela varia conforme a edição. O atributo `dsversao` é preservado.
- **Funai — terras indígenas poligonais**, a partir da Silver já produzida pela PoC 001. Na cópia explorada, havia 668 feições, incluindo diferentes fases administrativas.
- A BHAE foi avaliada no notebook de exploração e não é misturada automaticamente à BHO6. O detalhamento espacial orientou a escolha da BHO6; as lacunas nominais devem aparecer como indicadores de cobertura, não ser ocultadas por inferência de nomes.

## Silver: contrato de dados

O GeoPackage é lido com `pyogrio.open_arrow`, por lotes de tamanho configurável. Os campos originais são mantidos, com nomes em minúsculas, e a geometria passa a se chamar `geometry`. Strings são aparadas e vazios/valores literais "NULL" convertem-se em nulos. Os arquivos Raw não são alterados.

| Campo | Uso |
|---|---|
| `drn_pk`, `cotrecho` | Identificadores de origem, inteiros preservados e verificados de ponta a ponta. |
| `cocursodag`, `cobacia` | Códigos textuais, preservando zeros à esquerda. Não são contagens nem identificadores globalmente únicos de rios. |
| `nucomptrec` | Comprimento informado pela fonte, em km, antes do recorte. |
| `noriocomp`, `nooriginal` | Rótulos hidrográficos originais normalizados. |
| `nustrahler` | Ordem de Strahler conforme a fonte. |
| `dedominial`, `dsversao` | Atributos de classificação e versão de origem. |
| `is_coastline` | Marca exclusiva dos registros cujo `dedominial` indica "Linha de Costa". |
| `geometry` | Geometria linear WKB em GeoParquet, CRS SIRGAS 2000 (EPSG:4674). |

**Interrompem a execução:** base vazia, arquivo/layer inválido ou CRS incompatível, atributos obrigatórios ausentes, identificadores nulos/duplicados, comprimento informado nulo/não finito/não positivo, geometrias ausentes/vazias/inválidas/não lineares, divergência de contagem.

**São registrados como ressalvas:** ausência de nomes, códigos de cursos/bacias, ordem de Strahler ou tipo de domínio. Campos opcionais ausentes são preenchidos com nulos e registrados. A publicação ocorre apenas depois de a contagem e a unicidade global das chaves serem conferidas no arquivo gravado. Nem todos os erros semânticos plausíveis podem ser detectados pelas regras.

A compressão Zstandard reduz o armazenamento sem alterar a geometria. Os metadados de geometria e CRS seguem GeoParquet 1.0. Em vez de manter a fonte inteira em RAM e fazer um round-trip integral, lê-se a camada em lotes e verificam-se chaves e contagem no arquivo escrito.

## Gold: grão e relacionamentos

### Detalhe espacial — `hidrografia_territorial.parquet`

Uma linha por par TI/trecho ANA com interseção linear de extensão positiva.

| Campo | Uso |
|---|---|
| `codigo_ti` | Chave estrangeira para a Silver territorial. |
| `drn_pk`, `cotrecho`, `cocursodag`, `cobacia`, `nustrahler`, `dedominial`, `dsversao` | Proveniência e filtros de contexto. |
| `nome_hidrografico` | `noriocomp`, ou `nooriginal` quando o primeiro não está disponível. Nulo se ambos estiverem ausentes. |
| `comprimento_km` | Extensão geodésica da geometria recortada, em km, no elipsoide do CRS da fonte. |
| `geometry` | Trecho efetivamente situado no polígono ou em seu limite; partes desconectadas podem compor uma MultiLineString. |

O cruzamento utiliza um índice espacial STRtree sobre os polígonos de TI. As buscas retornam candidatos; os predicados exatos e a interseção identificam os trechos pertinentes. O comprimento é calculado com PyProj no elipsoide GRS 1980, a partir da geometria recortada, não do comprimento total da fonte. Interseções apenas pontuais são descartadas. As linhas de costa são preservadas na Silver e excluídas do indicador de drenagem.

### Indicadores — `indicadores_hidrograficos.parquet`

Uma linha por TI, inclusive sem trechos mapeados. A área usada como denominador provém da área calculada geodesicamente na PoC 001.

| Campo | Definição |
|---|---|
| `codigo_ti`, `nome_ti`, `ufs`, `area_calculada_ha` | Identificação e dimensão territorial, em hectares no campo de área. |
| `qtd_trechos` | Total de pares TI/trecho. |
| `extensao_km` | Soma de comprimentos recortados. |
| `qtd_trechos_nomeados` / `qtd_trechos_sem_nome` | Contagem de trechos com/sem rótulo disponível. |
| `extensao_nomeada_km` / `extensao_sem_nome_km` | Extensões das duas categorias. |
| `percentual_trechos_nomeados` | 100 × trechos nomeados / total de trechos. |
| `percentual_extensao_nomeada` | 100 × extensão nomeada / extensão total. |
| `qtd_nomes_distintos` | Quantidade de rótulos textuais distintos na TI. |
| `densidade_km_por_km2` | Extensão total em km / (área calculada em ha ÷ 100). |
| `status_hidrografia` | COM_DRENAGEM_MAPEADA ou SEM_DRENAGEM_MAPEADA. |

Contagens, extensões e densidade são zero quando nenhum trecho foi mapeado. Percentuais são nulos quando o denominador é zero.

### Nomenclaturas — `nomenclaturas_hidrograficas.parquet`

Uma linha por par TI/rótulo disponível. Campos: `codigo_ti`, `nome_hidrografico`, `qtd_trechos` e `extensao_km`. Rótulos iguais podem designar cursos diferentes e um mesmo curso pode ter nomes diferentes. Por isso a tabela não afirma quantos rios distintos existem.

## Operação e qualidade

Os relatórios JSON informam a linhagem, as contagens e as ressalvas. O relatório de execução Gold contém um identificador de execução, datas UTC, tamanhos dos arquivos e tempo de processamento. A opção `--sha256` registra o hash dos insumos lidos diretamente da execução, útil para comparar versões.

A etapa completa constrói as saídas em temporários e somente publica após a validação das duas etapas; uma falha de processamento preserva os produtos anteriores. A substituição é atômica por arquivo, não uma transação que abrange seis arquivos. Se houver interrupção do sistema durante a publicação, os arquivos podem pertencer a execuções diferentes. Reexecute o pipeline nesse caso. Não execute duas publicações concorrentes no mesmo destino. O relatório Gold é publicado por último.

Há proteção contra sobrescrita direta, links simbólicos e links físicos que aliasem os insumos ou as saídas. A orquestração verifica se os insumos mudaram (tamanho, identidade e data de modificação) entre o início e o fim. Uma alteração sofisticada que restaure esses atributos pode passar despercebida; a opção de hash documenta a versão observada, mas não autentica sua origem.

## Limitações analíticas

- Ausência de trechos mapeados não significa ausência de água.
- Trechos de fronteira ou dentro de TIs sobrepostas podem pertencer a mais de uma TI. Somar os comprimentos de todas as TIs não produz uma extensão nacional única.
- A densidade de drenagem depende da escala, da completude e da metodologia da fonte; é indicador físico, não proxy direto de dependência econômica, vulnerabilidade ou acesso à água.
- Uma linha hidrográfica não expressa área de superfície hídrica. Área em km² de água requer outra camada poligonal/raster e metodologia própria.
- Os códigos de bacia estão disponíveis para consultas no detalhe. Calcular áreas de bacia, frações territoriais ou fluxo a montante/jusante exigirá camada de ottobacias ou análise explícita de topologia da rede.
- Os produtos usam dados públicos; para publicação, observar as limitações de divulgação de informações territoriais sensíveis e a necessidade de contextualização com os povos indígenas.

## Testes

Os novos testes avaliam a Silver, a Gold e a orquestração ponta a ponta, incluindo códigos com zeros à esquerda, nomes ausentes, linhas de costa, duplicidade entre lotes, falhas de CRS/geometria/comprimento, recorte de linhas que cruzam polígonos, contato apenas pontual, geometrias multipartes, sobreposições, TIs sem trechos, consistência das tabelas, proteção dos insumos e preservação dos resultados anteriores em caso de falha.

```powershell
python -m pytest -q -W error -rs
lint-imports
```

### Execução nacional

A execução completa de 27/12/2026 processou os 5.503.393 trechos em 66,4 s (Silver 28,5 s, Gold 37,9 s) e gerou 329.921 pares TI/trecho. Das 668 TIs, 650 têm drenagem mapeada. Os valores estão em `relatorio_execucao_hidrografia.json`.

Um perfil posterior com 11 dos 84 lotes da Silver indicou onde o tempo se concentra: compressão Zstandard e validação das geometrias na Silver; interseção exata e decodificação de WKB na Gold. São operações necessárias ao contrato de dados, por isso o algoritmo foi mantido.

### Evidência de validação da entrega original

- 189 testes aprovados em Linux/Python 3.12, combinando a versão consultada do repositório com a nova PoC e a base pública de TIs fornecida anteriormente (147 testes da PoC 001 e 42 novos).
- Import Linter: contrato existente mantido, nenhum contrato quebrado.
- Execução independente da Silver com 100.001 trechos sintéticos.
- Execução completa também pela interface de linha de comando com os 668 polígonos reais da Funai e 668 linhas sintéticas posicionadas para testar os limites territoriais e a agregação. Todas as 668 TIs foram mantidas. Os indicadores desse teste não representam a hidrografia real.

A entrega inclui apenas os arquivos novos, sem dados, sem dependências empacotadas e sem alterações remotas no GitHub. A execução integral da BHO6, então pendente, está registrada acima.
