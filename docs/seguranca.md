# Segurança — Território Vivo

**Última revisão:** 29/12/2026 · **Escopo:** pipelines das PoCs 001 a 005 e dashboard

A revisão de 29/12/2026 executou o `bandit` sobre `src/`, `dashboards/` e `validate_quality.py` (nenhum apontamento), o `pip-audit` no ambiente local e em um ambiente limpo com Python 3.12 (somente o R5), uma busca por credenciais e caminhos pessoais e uma revisão por leitura do tratamento dos arquivos externos. Não houve teste de ataque ou corrupção sobre `.xlsm`, GeoTIFF ou a base de alertas.

Proteções das PoCs 003 a 005: a planilha é lida com `openpyxl`, que não executa macros; rasters e Shapefile têm a assinatura conferida antes de acionar o GDAL; todas reutilizam a proteção de caminhos. As fontes da PoC 005 têm SHA-256 registrado e reconferido antes da publicação. Legendas em HTML escapam os textos e os tooltips dos mapas são texto puro.

## Contexto de ameaça

Os pipelines são executados localmente, por quem escolhe os caminhos de entrada
e saída. Não expõem serviço de rede e trabalham com dados públicos. A dashboard
Streamlit é um serviço web sem autenticação, destinado ao uso local (ver R8). Os cenários relevantes são um arquivo de entrada adulterado e um
argumento incorreto na linha de comando.

Os testes de ataque e de corrupção descritos abaixo foram feitos na PoC 001. Na
PoC 002, a revisão de 27/12/2026 foi apenas por leitura do código; nas PoCs 003 a 005, por leitura, análise estática e testes das recusas de formato.

## Vulnerabilidades corrigidas

### V1 — Outro formato disfarçado de Shapefile

**Evidência:** o GDAL escolhe o driver pelo conteúdo do arquivo. Um VRT com
extensão `.shp` levou à Silver dados de outra pasta e de um servidor HTTP
local, com aprovação do Quality Gate.

**Correção:** `read_shapefile()` aplica duas barreiras complementares:

1. confere a assinatura do `.shp` antes de acionar o GDAL, pois a simples
   abertura de um VRT já pode acessar a rede;
2. confirma que o driver escolhido pelo GDAL é `ESRI Shapefile` antes de ler
   os registros.

**Limites:** a assinatura identifica o formato, mas não prova a origem nem a
integridade do arquivo. O pyogrio 0.13 não oferece uma lista de drivers
permitidos; a segunda barreira detecta o driver depois da abertura. A função
genérica `read_vector_file()` continua aceitando qualquer formato e não deve
receber arquivos não confiáveis.

### V2 — Sobrescrita dos arquivos da fonte

**Evidência:** `--report` ou `--silver` apontando para o `.dbf`, `.shx` ou
`.prj` da entrada destruiu o original em seis de seis tentativas.

**Correção:** antes da leitura, o pipeline resolve os caminhos e recusa
destinos com a mesma pasta e o mesmo nome-base da entrada, sem diferenciar
maiúsculas. Também reconhece links simbólicos e hard links.

**Limites:** a proteção abrange os componentes do Shapefile. Outros arquivos,
como o ZIP original, dependem da escolha correta do destino.

### R3 — Relatório de qualidade incompleto

**Evidência:** o gate aprovava um relatório com apenas uma regra `PASS`. O
pipeline sempre produzia as oito regras, portanto não havia exploração
conhecida.

**Correção:** o perfil da Funai declara `REQUIRED_RULE_IDS`, e o gate reprova
o relatório se faltar alguma. O parâmetro `required_rules` é opcional, para
que outros perfis reutilizem o gate com suas próprias regras.

**Limite:** sem `required_rules`, o gate não verifica se o relatório está
completo. Cada novo perfil deve declarar suas regras.

### V3 — Outro formato disfarçado de GeoPackage (antigo R9)

**Risco:** a PoC 002 conferia o driver só depois que o GDAL abria o arquivo.

**Correção:** a assinatura SQLite é conferida antes de qualquer acesso pelo GDAL; há teste com um VRT renomeado para `.gpkg`. Vale o mesmo limite de V1.

### V4 — Fórmulas em CSV exportado

**Risco:** um nome vindo de uma fonte adulterada, começando com `=`, `+`, `-` ou `@`, seria interpretado como fórmula por um editor de planilhas.

**Correção:** os CSV da dashboard prefixam esses textos com apóstrofo; números não mudam. Os Parquet e JSON não são alterados.

## Riscos residuais

| Risco | Evidência | Por que não corrigir agora | Quando revisar |
|---|---|---|---|
| R1 — Alteração da fonte não detectada | Com um bit trocado, a Silver saiu alterada em 19 de 25 variações do `.dbf` e em 6 de 25 do `.shp`. As 75 variações truncadas foram bloqueadas. | A fonte é baixada manualmente, e o SHA-256 do ZIP analisado está em [fontes de dados](fontes-de-dados.md). Um hash fixo no código impediria atualizações legítimas. | Ao automatizar o download ou manter um manifesto de versões. |
| R2 — E-mail institucional no histórico do Git | Consta nos metadados do primeiro commit, já enviado ao repositório remoto. Não é uma credencial. | Removê-lo exige reescrever o histórico publicado, decisão reservada à autora. | Antes de ampliar a divulgação do repositório. |
| R4 — Dados plausíveis, porém incorretos | Foram publicados um polígono na Europa, três geometrias idênticas e um nome igual a `-`. | São novas regras de qualidade, que exigem critérios de domínio, e não falhas de segurança. | **Revisão pendente:** a PoC 002 já faz cruzamentos espaciais com essas geometrias. Avaliar o efeito nos indicadores. |
| R5 — Pillow 13.0.0, CVE-2026-137940 | Apontada pelo `pip-audit`; detalhes abaixo. | Sem versão corrigida indicada na data da revisão. | A cada execução do `pip-audit`. |
| R6 — Troca do arquivo entre a verificação e a leitura | Identificado por análise do código, sem teste. | Exige outro processo com escrita na pasta local durante a execução. | Se a entrada passar a vir de pasta compartilhada ou de terceiros. |
| R7 — Versões de dependências não fixadas | O `pyproject.toml` usa faixas; a CI pode instalar versões diferentes das auditadas. | As faixas facilitam a manutenção da PoC. | Antes de uso em produção ou de publicar um pacote. |
| R8 — Dashboard acessível pela rede local | Por padrão, o Streamlit escuta em todas as interfaces de rede, e a dashboard não tem autenticação. Os dados são públicos. | O uso previsto é local. Para restringir ao próprio computador, inicie com `--server.address localhost`. | Antes de hospedar a dashboard ou incluir dados não públicos. |
| R10 — XML malicioso na planilha `.xlsm` | Identificado por análise: o projeto não instala `defusedxml`, que o `openpyxl` recomenda contra expansão de entidades. Sem teste. | A planilha é baixada manualmente do MapBiomas; o efeito seria esgotar memória. | Antes de aceitar planilhas de terceiros. |
| R11 — Publicação incompleta ou concorrente | A troca é atômica por arquivo, sem bloqueio entre execuções. | Os hashes do relatório permitem detectar a mistura na dashboard ([ADR 002](decisoes/002-publicacao-e-rastreabilidade.md)). | Antes de agendar execuções. |

### Pillow (CVE-2026-137940)

- **Severidade informada:** moderada (GHSA-rr9w-vmjp-9cg9).
- **Falha:** divisão ou módulo inteiro no `ImageMath` pode encerrar o processo.
- **Exposição:** o Pillow é instalado pelo Matplotlib, usado nos notebooks, e
  pelo Streamlit, usado na dashboard. Não é dependência dos pipelines, e o código
  em `src/` não o importa. Desde a PoC 004, `dashboards/mapa_cobertura.py` o usa
  para codificar o PNG do mapa, sem `ImageMath` e sem abrir imagens de terceiros.
- **Tratamento:** o alerta **não** é suprimido. O `pip-audit` continua
  terminando com código 1 no ambiente completo enquanto não houver correção.
- **Ação:** atualizar assim que o aviso indicar uma versão corrigida.

## Limitações da auditoria

- O teste de corrupção usou 150 variações de uma base sintética com três
  registros. Não busca falhas de memória no GDAL.
- Os testes locais foram feitos no Windows. O teste com link simbólico é pulado
  quando o sistema não permite criá-lo.
- Não foram avaliadas execuções simultâneas, o histórico de execuções da CI nem
  as configurações do repositório no GitHub. A CI não executa `bandit` nem `pip-audit`.
- O SHA-256 registrado mostra que o ZIP não mudou desde a análise; não
  comprova sua origem.

## Como repetir as verificações

```powershell
python -m pytest -v -W error
lint-imports
```

O Bandit e o `pip-audit` formam o extra opcional `security` do `pyproject.toml`
e não são necessários para executar o projeto. Prefira instalá-los em um ambiente
virtual separado, para não misturá-los às dependências auditadas. A partir da raiz do repositório:

```powershell
# No ambiente do projeto
python -m pip freeze --exclude-editable | Out-File -Encoding ascii "$env:TEMP\ambiente.txt"

# No ambiente das ferramentas
bandit -r src dashboards validate_quality.py
pip-audit --no-deps --disable-pip -r "$env:TEMP\ambiente.txt" -s osv
```

Revise este documento ao incluir uma nova fonte, automatizar downloads, expor
um serviço ou processar arquivos enviados por terceiros.
