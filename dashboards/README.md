# Dashboard local de água, hidrografia, cobertura da terra e alertas

A dashboard permite explorar a drenagem da ANA BHO6, a superfície de água do MapBiomas as mudanças de cobertura da terra e os alertas de desmatamento nas Terras Indígenas da Funai. Ela lê os arquivos das PoCs 002 a 005 e a Silver territorial da PoC 001; abrir ou atualizar a dashboard não reexecuta o pipeline.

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

Opcionais, para a aba de cobertura da terra (`python -m territorio_vivo.cobertura_terra`), uma subpasta por análise:

```text
data/gold/cobertura_terra/<análise>/   # tabelas, GeoTIFF e relatório de execução
```

Opcionais, para a aba de alertas (`python -m territorio_vivo.alertas_desmatamento`), uma subpasta por análise:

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

## Abas

A terra indígena escolhida na barra lateral define apenas a aba **Terra indígena** (e o valor inicial da comparação).

| Aba | Drenagem | Superfície de água |
|---|---|---|
| Panorama nacional | Cobertura, TIs sem trecho, maiores extensões | Totais, série anual, mapa de variação, maiores reduções e aumentos |
| Terra indígena | Indicadores, mapa, nomes e trechos | Indicadores, série anual e quinquênios |
| Comparação entre TIs | Barras e tabela (até oito TIs) | Séries anuais e tabela, com o mesmo seletor |
| Qualidade e método | Completude e ressalvas | Cobertura, zeros e TIs sem registro |

## Uso e cobertura da terra

A aba é independente da barra lateral: a análise é escolhida na própria aba. Ela mostra identificação, indicadores de interior e entorno, composição por classe (cores da legenda oficial), variações absolutas, matriz e ranking de transições, mapa das mudanças e o CSV dos indicadores.

- **Nada é recalculado.** Áreas e percentuais vêm da Gold; a interface apenas filtra, ordena, rearranja e formata.
- **Entorno.** A tela informa a sobreposição com outras TIs medida pela Gold da própria análise. Análises geradas antes desse cálculo pedem a reexecução do pipeline.
- **Mapa.** O GeoTIFF é reduzido em memória para até 1.600 pixels de lado (vizinho mais próximo) e enviado como imagem PNG. Manchas pequenas podem não aparecer. O arquivo analítico não é alterado. A imagem é esticada entre os limites geográficos, o que é adequado a recortes pequenos como este, próximo ao equador.

Há TIs homônimas na base; por isso os gráficos identificam cada uma por código e nome.

Textos que começam com `=`, `+`, `-` ou `@` saem precedidos de apóstrofo, para não serem executados como fórmula.

Os CSV usam UTF-8 com BOM, vírgula como separador, ponto decimal e os mesmos rótulos das tabelas. No Excel em português, importe-os por **Dados > De Texto/CSV**, com os códigos como texto.

Na tela, números seguem o padrão brasileiro. A tabela de trechos usa o formato do navegador.

## Alertas de desmatamento

A aba também é independente da barra lateral. Mostra território, período, entorno e data da exportação; alertas distintos, interseções e alertas nas duas zonas; comparação absoluta e proporcional; série anual de quantidade e área; vetores de pressão; mapa com filtros de ano e zona (o tooltip traz código, datas, vetor e área intersectada) e quatro CSV. Os filtros do mapa não alteram os indicadores. Nada é recalculado na interface. Metodologia e ressalvas na [documentação da PoC 005](../docs/poc-005-alertas.md).

## Disponibilidade e consistência

Sem a Gold da hidrografia, as abas que dependem dela mostram como gerá-la e as de cobertura e alertas continuam funcionando. Nas quatro análises, a tela avisa quando os arquivos não correspondem aos hashes do relatório (publicação incompleta); em cobertura e alertas, também quando o limite territorial mudou depois da análise.

## Organização do código

| Arquivo | Responsabilidade |
|---|---|
| `app.py` | Página, seleção e abas. |
| `painel_hidrografia.py` | Visões da drenagem. |
| `painel_agua.py` e `mapa_agua.py` | Visões e mapa da superfície de água. |
| `painel_cobertura.py` e `mapa_cobertura.py` | Visões e mapa da cobertura da terra. |
| `painel_alertas.py` e `mapa_alertas.py` | Visões e mapa dos alertas. |
| `ui_comum.py` | Formatação, rótulos, exportação e conferências de consistência. |
| `design_system/` e `assets/` | Aparência: tokens, componentes, gráficos e mapas. Ver [design system](../docs/design-system.md). |

Depois de alterar um módulo de painel, reinicie o Streamlit.

## Mapas

O mapa da TI mostra o limite (com áreas internas excluídas), a drenagem e, quando solicitado, o trecho em foco em laranja. O campo de aproximação aceita apenas trechos da TI selecionada; o zoom máximo é o nível 13.

O mapa nacional de água colore cada TI pela variação entre 1985–1989 e 2021–2025. A escala satura no percentil 95; TIs sem registro e indicadores não calculáveis têm cores próprias. Os limites são simplificados e arredondados somente para o desenho.

O mapa base (CARTO) requer acesso à internet.

## Desempenho

O Streamlit reexecuta o app inteiro a cada interação, inclusive as abas não visíveis. Por isso leituras, caminhos e o GeoJSON nacional ficam em cache, invalidado pela data de modificação dos arquivos. Medições locais com `AppTest` sobre os dados reais, em 28/12/2026, sem contar o desenho no navegador (TIs pequenas; antes = versão anterior da consolidação):

| Medida | Antes | Depois |
|---|---:|---:|
| Carga inicial | 3,8 s | 3,3 s |
| Nova execução | 0,19 s | 0,20 s |
| Troca de TI | 0,46 s | 0,30–0,35 s |
| JSON do mapa nacional de água | 4,1 MB | 0,73 MB |

Na revisão da PoC 002, a TI com mais trechos (22.681) enviava 7,3 MB ao mapa e levava cerca de 0,5 s por execução em cache.

## Testes

```powershell
python -m pytest -q -W error tests/test_dashboard_hidrografia.py tests/test_dashboard_cobertura.py tests/test_dashboard_alertas.py tests/test_design_system.py
```

Os testes usam dados sintéticos e são pulados quando o Streamlit não está instalado.

## Limites de interpretação

“Classe mantida” não comprova conservação ambiental, e as diferenças entre interior e entorno não demonstram causa. A superfície de água não mede volume nem disponibilidade. “Sem registro” no MapBiomas é diferente de zero. “Sem drenagem mapeada” significa que nenhum trecho linear da BHO6 foi encontrado no polígono da TI. Isso não comprova ausência de rios ou de água. Os rótulos da fonte não identificam necessariamente rios únicos. A extensão do panorama soma resultados por TI e pode repetir trechos que cruzam territórios compartilhados ou sobrepostos. A densidade é extensão linear cartografada dividida pela área territorial; não mede dependência econômica nem disponibilidade hídrica. Como a BHO6 é uma camada de linhas, ela não permite calcular área de água em km².
