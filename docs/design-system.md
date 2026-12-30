# Design system da dashboard

Identidade de **observatório científico**: mapas e dados em primeiro plano, poucos elementos decorativos, sem gradientes de fundo, sombras ou animações. Este documento descreve o que está em `dashboards/design_system/` e `.streamlit/config.toml`.

## Organização

| Arquivo | Responsabilidade |
|---|---|
| `.streamlit/config.toml` | Tema nativo: cores, fontes, raios, tamanhos, tabelas, barra lateral. |
| `design_system/tokens.py` | Valores visuais. Módulo puro, sem Streamlit. |
| `design_system/theme.py` | Configuração da página e injeção de `assets/styles.css`. |
| `design_system/components.py` | Cabeçalhos, indicadores, ficha, procedência, nota, estados, filtros, tabela. |
| `design_system/charts.py` | Eixo pt-BR, série anual, barras, cor por zona. |
| `design_system/maps.py` | Enquadramento, contornos, tooltip, legendas, rampa por período. |
| `ui_comum.py` | Formatação de números, rótulos, CSV e conferências de consistência. |

A camada só apresenta: não lê a Silver, não calcula indicadores e não altera a Gold.

O `config.toml` repete parte dos tokens porque o Streamlit não lê Python. `tests/test_design_system.py` falha se os dois divergirem. O tema vale quando o app é iniciado na raiz do projeto.

O CSS usa classes próprias (`tv-*`) e uma regra em `.stApp` para números tabulares. A única exceção aos seletores `data-testid` empilha mapa e notas abaixo de 1200 px ([ADR 003](decisoes/003-arquitetura-da-informacao.md)). Não há JavaScript nem dependência nova.

A marca provisória (`assets/marca.svg`, só texto) aparece no topo da barra lateral; recolhida, vira o ícone da aba.

## Cores

### Institucionais

| Token | Cor | Uso |
|---|---|---|
| `PRIMARY` | `#193D32` | Marca, barra lateral |
| `SECONDARY` | `#43866B` | Destaques gráficos |
| `ACTION` | `#3A735C` | Botões, seleção, aba ativa |
| `ACCENT` | `#A8C5AC` | Destaques na barra lateral |
| `BACKGROUND` / `SURFACE` | `#F4F2EA` / `#FFFFFF` | Fundo e superfícies |
| `TEXT_PRIMARY` / `TEXT_SECONDARY` | `#252E2B` / `#52665C` | Textos |
| `BORDER` | `#D8DED8` | Divisórias |

`ACTION` é uma variante de `SECONDARY`: branco sobre `#43866B` dá 4,3:1, abaixo de 4,5:1.

### Temáticas

| Domínio | Token | Cor |
|---|---|---|
| Recursos hídricos | `AGUA` | `#287D9A` |
| Vegetação e conservação | `VEGETACAO` | `#43866B` |
| Uso e ocupação do solo | `USO_DO_SOLO` | `#C58B39` |
| Pressões ambientais | `PRESSAO` | `#B84232` |
| Limites territoriais | `TERRITORIO` | `#776B9A` |
| Ausência de informação | `SEM_INFORMACAO` | `#A4AAA5` |

Elas identificam o domínio e **não formam uma paleta categórica**: `AGUA` e `TERRITORIO` são praticamente iguais para quem tem deuteranopia (ΔE 0,9).

### Semânticas da interface

Cada uma é um par texto/fundo, diferente das temáticas, com contraste mínimo de 4,5:1.

| Token | Texto | Fundo |
|---|---|---|
| `SUCESSO` | `#1F6B3A` | `#E6F2E9` |
| `ATENCAO` | `#7A5200` | `#FBF0D5` |
| `ERRO` | `#96231A` | `#FAE7E5` |
| `INFORMACAO` | `#1F5E75` | `#E5F0F4` |
| `NEUTRO` | `#52665C` | `#ECEEE9` |
| `AUSENCIA` | `#555B57` | `#EEF0EE` |

## Tipografia

Títulos em Manrope, texto em Inter e códigos em IBM Plex Mono **quando instaladas na máquina**; senão Segoe UI, Arial e Consolas. Nenhuma fonte é baixada de CDN nem versionada no repositório.

| Elemento | Tamanho |
|---|---|
| Título de página (`h1`) | 30 px |
| Título secundário (`h2`) | 24 px |
| Seção (`h3`) | 22 px |
| Componente (`h4`) | 17 px |
| Texto | 15 px |
| Metadado e legenda | 13 px |
| Valor de indicador | 32 px |

## Espaçamento e geometria

Escala de 4, 8, 12, 16, 24, 32 e 48 px (`--tv-space-1` a `--tv-space-7`). Raio de 6 px, contornos de 1 px, sem sombras. Os indicadores têm 220 px de largura (135 px dentro dos cartões por zona) e quebram a linha quando falta espaço, em vez de truncar o valor.

## Componentes

| Componente | Quando usar |
|---|---|
| `cabecalho_pagina`, `cabecalho_secao`, `titulo_componente` | Hierarquia de títulos; o cabeçalho de página mostra a abrangência. |
| `mapa_e_leitura` | Mapa (2/3) com notas ao lado; empilha em telas médias. |
| `fundamentacao` | Método, fontes e limitações, recolhidos ao fim da página. |
| `Indicador`, `grupo_indicadores` | Medidas. O nome ou o valor traz a unidade. |
| `indicador_variacao` | Mudanças: sinal explícito e "Aumento", "Redução" ou "Sem mudança". |
| `ficha` | Atributos que identificam a análise e não são medidas. |
| `metadados` | Fonte, recorte, território e método de um grupo de indicadores. |
| `nota_metodologica` | Ressalvas necessárias à leitura, sempre visíveis. |
| `estado` | Ausências e falhas (tabela abaixo). |
| `tabela` | Tabelas com largura total e sem índice. |
| `ui_comum.baixar_csv` | Exportação, com proteção contra fórmulas. |

```python
from design_system.components import Indicador, grupo_indicadores, indicador_variacao, metadados
from ui_comum import formatar

grupo_indicadores([
    Indicador("Superfície em 2025", formatar(ti["area_agua_2025_km2"], 2, " km²")),
    indicador_variacao("Variação absoluta", ti["variacao_ha"], 1, " ha"),
], titulo="Superfície de água")
metadados(fonte="MapBiomas Água, Coleção 5", recorte="1985–2025", metodo="docs/poc-003-agua.md")
```

Os indicadores não têm botões de detalhamento. Para um drill-down futuro, `Indicador` pode ganhar um campo de destino sem mudar os painéis que já o usam.

## Cartografia

| Elemento | Convenção |
|---|---|
| Limite da TI | `#4E4470`, 2,5 px |
| Limite externo do entorno | `#776B9A`, 1,5 px |
| Feição selecionada | `#D35400`, 4 px |
| Drenagem | `AGUA` |
| Variação da água | Divergente centrada em zero: `PRESSAO` → `#F2F0EA` → `AGUA` |
| Sem registro / não calculável | `#A4AAA5` / `#6E7470` |
| Alertas | Um matiz vermelho, do claro (ano mais antigo) ao escuro (mais recente) |
| Cobertura | Cores oficiais do MapBiomas; transições com as cores gravadas no GeoTIFF |
| Zonas em gráficos | Interior `#2E8B66`, entorno `#C58B39`, sempre com legenda |
| Mapa base | CARTO claro |

O limite da TI usa um tom escuro do violeta territorial para se separar da água e das transições também pela luminosidade. Tooltips são texto puro, nunca HTML.

## Estados informacionais

| Situação | Como aparece |
|---|---|
| Valor observado igual a zero | Número `0` no indicador; não é um estado |
| Filtros sem resultado | `estado("sem_resultado")`, sem atribuir a ausência à fonte |
| Sem cobertura ou registro na fonte | `estado("sem_cobertura")`; valores ausentes como "Sem dado", "Sem registro" ou "—" |
| Análise não processada | `estado("nao_processado")`, com o comando |
| Arquivo indisponível | `estado("indisponivel")` |
| Dados inconsistentes ou desatualizados | `estado("inconsistente")` |
| Falha de leitura ou processamento | `estado("falha")` |
| Carregamento | Indicador de progresso do cache |

A dashboard não sabe se um pipeline falhou sem publicar nada: os pipelines não registram falhas. Nesse caso a tela mostra o resultado anterior ou "não processada".

## Acessibilidade

- Texto com contraste mínimo de 4,5:1.
- Cor nunca é o único sinal: legendas, rótulos, tooltips, sinal numérico e tabelas acompanham os gráficos.
- Não distinguir categorias apenas por vermelho e verde.
- `USO_DO_SOLO` (2,6:1) e `SEM_INFORMACAO` (2,1:1) só servem para preenchimentos, nunca para texto.
- O par de zonas tem distinção para daltonismo na faixa mínima (ΔE 8,4): manter legenda.
- Os mapas não têm alternativa textual completa; as tabelas e os CSV cobrem os valores, não a localização.

## Limitações do Streamlit

- Um único modelo de tooltip por mapa: os contornos não têm tooltip próprio nos mapas de alertas e de drenagem.
- Larguras de colunas de tabelas são automáticas; em telas estreitas há rolagem horizontal.
- Não há ponto de quebra configurável; abaixo de 640 px o próprio Streamlit empilha as colunas.
- No Streamlit 1.51, `metricValueFontSize` é ignorado com um aviso no log.
- O mapa base depende de internet.

## Comparações

Capturas com dados reais, em 30/12/2026, logo após a adoção do design system e antes da [reorganização em páginas](decisoes/003-arquitetura-da-informacao.md):

![Panorama nacional a 1440 px](imagens/design-system/panorama_1440.png)
![Indicadores de alertas a 1440 px](imagens/design-system/alertas_indicadores_1440.png)
![Mapa de alertas a 1440 px](imagens/design-system/alertas_mapa_1440.png)
![Terra indígena a 768 px](imagens/design-system/terra_indigena_768.png)
