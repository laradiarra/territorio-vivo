# Dashboard local de água, hidrografia, cobertura da terra e alertas

A dashboard permite explorar a drenagem da ANA BHO6, a superfície de água do MapBiomas, as mudanças de cobertura da terra e os alertas de desmatamento nas Terras Indígenas da Funai. Ela lê os arquivos das PoCs 002 a 005 e a Silver territorial da PoC 001; abrir ou atualizar a dashboard não reexecuta o pipeline.

## Requisitos e execução

Na raiz do projeto, com o ambiente virtual ativo, instale as dependências da dashboard:

```powershell
python -m pip install -e ".[dashboard]"
```

O mapa usa `width="stretch"`, disponível a partir do Streamlit 1.51. Versões anteriores não são compatíveis.

Inicie a dashboard:

```powershell
python -m streamlit run dashboards/app.py
```

O terminal mostra o endereço local, normalmente `http://localhost:8501`. Para encerrar, pressione `Ctrl+C` no terminal. Depois de substituir o arquivo da dashboard, encerre e inicie o Streamlit novamente.

## Arquivos necessários

O app espera as saídas da PoC 002 e a Silver territorial da PoC 001:

```text
data/silver/territorio/terras_indigenas.parquet
data/silver/hidrografia/relatorio_qualidade_hidrografia.json
data/gold/hidrografia/indicadores_hidrograficos.parquet
data/gold/hidrografia/hidrografia_territorial.parquet
data/gold/hidrografia/nomenclaturas_hidrograficas.parquet
```

Opcionais, para as visões de superfície de água (`python -m territorio_vivo.mapbiomas_agua`):

```text
data/gold/agua/superficie_agua_territorial_anual.parquet
data/gold/agua/indicadores_agua_territorial.parquet
data/silver/mapbiomas/relatorio_qualidade_superficie_agua.json
```

Opcionais, para a página de cobertura da terra (`python -m territorio_vivo.cobertura_terra`), uma subpasta por análise:

```text
data/gold/cobertura_terra/<análise>/   # tabelas, GeoTIFF e relatório de execução
```

Opcionais, para a página de monitoramento ambiental (`python -m territorio_vivo.alertas_desmatamento`), uma subpasta por análise:

```text
data/gold/alertas/<análise>/            # tabelas, geometrias e relatório de execução
```

Gold gerada antes da inclusão de `colecao` e `classes` no relatório precisa ser refeita com `--etapa gold`.

Se os produtos Gold ainda não existem ou precisam refletir outra versão da fonte, execute o pipeline:

```powershell
python -m territorio_vivo.hidrografia
```

Não é necessário executar o pipeline apenas para reiniciar ou atualizar a interface.

Se o pipeline publicar novos arquivos com a dashboard aberta, a próxima interação já lê a versão nova: o cache considera a data de modificação de cada arquivo. Se os indicadores e os trechos de uma TI divergirem na contagem, a dashboard mostra um aviso, pois os arquivos podem vir de execuções diferentes.

## Páginas

A navegação fica na barra lateral. Só a página escolhida é executada, e cada endereço pode ser aberto diretamente.

| Grupo | Página | Endereço | Conteúdo | Abrangência |
|---|---|---|---|---|
| Explorar | Panorama nacional | `/` | Contagens, mapa das TIs, síntese hídrica, cobertura das fontes | Nacional |
| Explorar | Territórios | `/territorios` | Uma TI: drenagem (mapa, nomes, trechos) ou superfície de água | Nacional |
| Explorar | Comparação territorial | `/comparacao_territorial` | Até oito TIs; gráficos a partir de duas | Nacional |
| Analisar | Recursos hídricos | `/recursos_hidricos` | Totais de drenagem ou de água, mapa de variação e série anual | Nacional |
| Analisar | Uso e cobertura da terra | `/uso_e_cobertura` | Interior e entorno, mapa das mudanças, composição, transições | Estudo piloto |
| Analisar | Monitoramento ambiental | `/monitoramento_ambiental` | Alertas de desmatamento: indicadores, mapa e séries | Estudo piloto |
| Conhecer | Fontes e metodologia | `/fontes_e_metodologia` | Fontes, abrangência e leitura dos resultados | — |
| Conhecer | Qualidade dos dados | `/qualidade_dos_dados` | Situação das publicações e limitações | — |
| Conhecer | Sobre o projeto | `/sobre_o_projeto` | Escopo e estágio atual | — |

Cada filtro fica na página que ele altera e mantém o valor enquanto se navega pelo menu ou pelos links internos. Recarregar o navegador ou digitar um endereço recomeça com os valores padrão. As decisões estão no [ADR 003](../docs/decisoes/003-arquitetura-da-informacao.md).

Em cada página temática, os indicadores vêm primeiro, seguidos de mapas e gráficos. Tabelas, exportações e metodologia ficam em blocos recolhidos; as ressalvas necessárias à leitura continuam visíveis.

## Exploração interativa

| Onde | Ação | Efeito | Sem usar o mapa |
|---|---|---|---|
| Panorama nacional | Clicar em uma TI | Resumo e botão **Abrir em Territórios**, que leva a TI já selecionada | Busca por nome ou código |
| Territórios e Recursos hídricos | Clicar em um trecho | Aproxima o trecho e mostra os atributos; um botão volta ao enquadramento da TI | Campo de código ou linha da tabela |
| Territórios | Filtrar trechos por nome e ordem | Tabela e CSV passam a conter a consulta | — |
| Comparação territorial | Alternar a medida | Um gráfico por medida de drenagem ou de água | — |
| Monitoramento ambiental | Filtrar ano e zona | Seção **Explorar um recorte**: indicadores, mapa, gráficos, registros e CSV | — |
| Monitoramento ambiental | Clicar em um alerta | Atributos e aproximação | Linha da tabela de registros |
| Uso e cobertura da terra | Escolher categorias de transição | Mapa, valores, transições que as compõem e CSV | Controles (a imagem não é clicável) |

Alertas e trechos ocupam poucos pixels: aproxime o mapa ou use a tabela. Sem aceleração gráfica, o navegador pode ignorar cliques em mapas grandes. Decisões e limitações no [ADR 004](../docs/decisoes/004-interatividade-analitica.md).

## Uso e cobertura da terra

A análise é escolhida na própria página. Ela mostra identificação, indicadores de interior e entorno, composição por classe (cores da legenda oficial), variações absolutas, matriz e ranking de transições, mapa das mudanças e o CSV dos indicadores.

- **Nada é recalculado.** Áreas e percentuais vêm da Gold; a interface apenas filtra, ordena, rearranja e formata.
- **Entorno.** A tela informa a sobreposição com outras TIs medida pela Gold da própria análise. Análises geradas antes desse cálculo pedem a reexecução do pipeline.
- **Mapa.** O GeoTIFF é reduzido em memória para até 1.600 pixels de lado (vizinho mais próximo) e enviado como imagem PNG. Manchas pequenas podem não aparecer. O arquivo analítico não é alterado. A imagem é esticada entre os limites geográficos, o que é adequado a recortes pequenos como este, próximo ao equador.

Há TIs homônimas na base; por isso os gráficos identificam cada uma por código e nome.

Textos que começam com `=`, `+`, `-` ou `@` saem precedidos de apóstrofo, para não serem executados como fórmula.

Os CSV usam UTF-8 com BOM, vírgula como separador, ponto decimal e os mesmos rótulos das tabelas. No Excel em português, importe-os por **Dados > De Texto/CSV**, com os códigos como texto.

Na tela, números seguem o padrão brasileiro. A tabela de trechos usa o formato do navegador.

## Alertas de desmatamento

A análise é escolhida na própria página. Ela mostra território, período, entorno e data da exportação; alertas distintos, interseções e alertas nas duas zonas; comparação absoluta e proporcional; série anual de quantidade e área; vetores de pressão; mapa com filtros de ano e zona (o tooltip traz código, datas, vetor e área intersectada) e a exportação em CSV. Os indicadores de **Período completo** vêm da Gold e não mudam com os filtros. A seção **Explorar um recorte** recalcula contagens e áreas para os anos e zonas escolhidos, com as mesmas funções do pipeline, sem somar áreas sobrepostas. Metodologia e ressalvas na [documentação da PoC 005](../docs/poc-005-alertas.md).

## Disponibilidade e consistência

Sem a Gold da hidrografia, as páginas que dependem dela mostram como gerá-la e as de cobertura e alertas continuam funcionando. Nas quatro análises, a tela avisa quando os arquivos não correspondem aos hashes do relatório (publicação incompleta); em cobertura e alertas, também quando o limite territorial mudou depois da análise.

## Organização do código

| Arquivo | Responsabilidade |
|---|---|
| `app.py` | Configuração e navegação. |
| `contexto.py` | Caminhos, registro das páginas, filtros persistentes e dados compartilhados. |
| `paginas/` | Uma página por arquivo; compõem os painéis. |
| `painel_hidrografia.py` | Visões da drenagem. |
| `painel_agua.py` e `mapa_agua.py` | Visões e mapa da superfície de água. |
| `painel_cobertura.py` e `mapa_cobertura.py` | Visões e mapa da cobertura da terra. |
| `painel_alertas.py` e `mapa_alertas.py` | Visões e mapa dos alertas. |
| `recorte_alertas.py` | Indicadores de um recorte de anos e zonas, com as funções da Gold. |
| `ui_comum.py` | Formatação, rótulos, exportação e conferências de consistência. |
| `design_system/` e `assets/` | Aparência: tokens, componentes, gráficos e mapas. Ver [design system](../docs/design-system.md). |

Depois de alterar um módulo de painel, reinicie o Streamlit.

## Mapas

O mapa da TI mostra o limite (com áreas internas excluídas), a drenagem e, quando solicitado, o trecho em foco em laranja. O campo de aproximação aceita apenas trechos da TI selecionada; o zoom máximo é o nível 13.

O mapa nacional de água colore cada TI pela variação entre 1985–1989 e 2021–2025. A escala satura no percentil 95; TIs sem registro e indicadores não calculáveis têm cores próprias. Os limites são simplificados e arredondados somente para o desenho.

O mapa base (CARTO) requer acesso à internet.

## Desempenho

O Streamlit reexecuta a página atual a cada interação. Leituras, caminhos e o GeoJSON nacional ficam em cache, invalidado pela data de modificação dos arquivos. Medições locais com `AppTest` sobre os dados reais, em 30/12/2026, sem contar o desenho no navegador:

| Medida | Página única com abas | Páginas separadas |
|---|---:|---:|
| Carga inicial | 3,7–4,5 s | 3,6–4,1 s |
| Nova execução | 0,28–0,35 s | 0,01–0,09 s |
| Mapas montados por execução | 4 | no máximo 1 |
| JSON de mapas por execução | 1.782 KB | até 784 KB |
| Gráficos, tabelas e downloads por execução | 15, 16 e 11 | até 4, 2 e 4 |

A carga inicial quase não muda porque é dominada pela importação das bibliotecas e pela primeira preparação do mapa nacional.

Na revisão da PoC 002, a TI com mais trechos (22.681) enviava 7,3 MB ao mapa e levava cerca de 0,5 s por execução em cache.

Com a interatividade analítica (30/12/2026, mesma máquina e método, duas rodadas):

| Medida | Antes | Depois |
|---|---:|---:|
| Carga inicial | 3,5–3,9 s | 3,5–3,6 s |
| Nova execução, monitoramento ambiental | 0,09 s | 0,11 s |
| Nova execução, uso e cobertura | 0,05 s | 0,07 s |
| JSON do mapa nacional | 700 KB | 713 KB |

Interações, com uma execução cada: selecionar uma TI no panorama, 0,13 s; calcular um recorte novo de alertas, 0,14–0,17 s; abrir a TI Yanomami em Territórios, 0,83 s.

## Testes

```powershell
python -m pytest -q -W error tests/test_dashboard_hidrografia.py tests/test_dashboard_cobertura.py tests/test_dashboard_alertas.py tests/test_design_system.py tests/test_navegacao.py tests/test_interatividade.py
```

Os testes usam dados sintéticos e são pulados quando o Streamlit não está instalado.

## Limites de interpretação

“Classe mantida” não comprova conservação ambiental, e as diferenças entre interior e entorno não demonstram causa. A superfície de água não mede volume nem disponibilidade. “Sem registro” no MapBiomas é diferente de zero. “Sem drenagem mapeada” significa que nenhum trecho linear da BHO6 foi encontrado no polígono da TI. Isso não comprova ausência de rios ou de água. Os rótulos da fonte não identificam necessariamente rios únicos. A extensão do panorama soma resultados por TI e pode repetir trechos que cruzam territórios compartilhados ou sobrepostos. A densidade é extensão linear cartografada dividida pela área territorial; não mede dependência econômica nem disponibilidade hídrica. Como a BHO6 é uma camada de linhas, ela não permite calcular área de água em km².
