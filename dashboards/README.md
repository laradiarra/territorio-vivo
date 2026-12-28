# Dashboard local de hidrografia

A dashboard permite explorar os trechos da ANA BHO6 encontrados dentro das Terras Indígenas da Funai. Ela lê os arquivos produzidos pela PoC 002 e pela Silver territorial da PoC 001; abrir ou atualizar a dashboard não reexecuta o pipeline.

## Requisitos e execução

Na raiz do projeto, com o ambiente virtual ativo, instale as dependências da dashboard:

```powershell
python -m pip install -e ".[dashboard]"
```

O mapa usa `width="stretch"`, disponível a partir do Streamlit 1.51. Versões anteriores não são compatíveis.

Inicie a dashboard:

```powershell
python -m streamlit run dashboards/app_hidrografia.py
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

Se os produtos Gold ainda não existem ou precisam refletir outra versão da fonte, execute o pipeline:

```powershell
python -m territorio_vivo.hidrografia
```

Não é necessário executar o pipeline apenas para reiniciar ou atualizar a interface.

Se o pipeline publicar novos arquivos com a dashboard aberta, a próxima interação já lê a versão nova: o cache considera a data de modificação de cada arquivo. Se os indicadores e os trechos de uma TI divergirem na contagem, a dashboard mostra um aviso, pois os arquivos podem vir de execuções diferentes.

## Abas

- **Panorama nacional:** total de TIs, quantas têm ao menos um trecho linear encontrado, quantas não têm, lista dessas TIs e as dez com maior extensão mapeada. Também permite baixar os indicadores de todas as TIs.
- **Visão territorial:** mapa e indicadores da TI selecionada, tabela de rótulos e tabela de trechos. Permite baixar nomenclaturas e trechos em CSV.
- **Comparação entre TIs:** compara até oito territórios e permite baixar a seleção em CSV.
- **Qualidade dos dados:** resume nomes disponíveis, ausências e ressalvas da ingestão.

Há TIs homônimas na base. Por isso o gráfico comparativo identifica cada barra por código e nome.

Os arquivos CSV usam codificação UTF-8 com BOM, vírgula como separador de colunas e ponto decimal. No Excel em português, importe-os por **Dados > De Texto/CSV**. Defina os códigos como texto para preservar zeros à esquerda.

## Mapa e aproximação por `cotrecho`

O campo de aproximação aceita apenas trechos da TI selecionada. O trecho escolhido aparece em vermelho e o mapa se ajusta para mostrá-lo inteiro, com aproximação máxima no nível 13. **Limpar aproximação** volta ao enquadramento da TI.

O contorno inclui os limites internos de TIs com áreas excluídas do polígono. As coordenadas enviadas ao navegador são arredondadas para seis casas decimais (cerca de 0,1 m), apenas para o desenho. As medidas vêm da Gold e não são recalculadas.

## Desempenho

A cada interação, o Streamlit reexecuta o app inteiro, inclusive as abas que não estão visíveis. Por isso as leituras e os caminhos do mapa ficam em cache para as oito TIs mais recentes. Na TI com mais trechos (22.681), medições locais com o `AppTest`, sem contar o desenho no navegador, indicaram:

| Medida | Antes | Depois |
|---|---:|---:|
| Nova execução com a TI em cache | cerca de 1,1 s | cerca de 0,5 s |
| JSON enviado ao mapa | 25,2 MB | 7,3 MB |

## Testes

```powershell
python -m pytest -q -W error tests/test_dashboard_hidrografia.py
```

Os testes usam dados sintéticos e são pulados quando o Streamlit não está instalado.

## Limites de interpretação

“Sem drenagem mapeada” significa que nenhum trecho linear da BHO6 foi encontrado no polígono da TI. Isso não comprova ausência de rios ou de água. Os rótulos da fonte não identificam necessariamente rios únicos. A extensão do panorama soma resultados por TI e pode repetir trechos que cruzam territórios compartilhados ou sobrepostos. A densidade é extensão linear cartografada dividida pela área territorial; não mede dependência econômica nem disponibilidade hídrica. Como a BHO6 é uma camada de linhas, ela não permite calcular área de água em km².
