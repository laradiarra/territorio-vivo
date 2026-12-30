# ADR 003: arquitetura da informação da dashboard

- **Situação:** aceita
- **Data:** 30/12/2026

## Contexto

A dashboard era uma página única com abas e um seletor de terra indígena na barra lateral. O Streamlit executava todas as abas a cada interação: quatro mapas, quinze gráficos e dezesseis tabelas, mesmo que só uma aba estivesse visível. O seletor lateral valia para uma aba e o valor inicial de outra, o que sugeria um alcance que ele não tinha. As telas de cobertura e alertas passavam de 4.700 px de altura em 1440 px de largura.

## Decisões

### 1. Páginas nativas, agrupadas por intenção

`st.navigation` na barra lateral, com uma página por arquivo em `dashboards/paginas/`:

| Grupo | Páginas |
|---|---|
| Explorar | Panorama nacional, Territórios, Comparação territorial |
| Analisar | Recursos hídricos, Uso e cobertura da terra, Monitoramento ambiental |
| Conhecer | Fontes e metodologia, Qualidade dos dados, Sobre o projeto |

Só a página escolhida é executada. As páginas chamam os painéis que já existiam; não há segunda implementação de nenhum indicador. O nome do arquivo é também o endereço (`/recursos_hidricos`), sem `url_path`, porque o `AppTest` do Streamlit 1.51 identifica a página pelo nome do arquivo.

`app.py` só registra a navegação. Caminhos, filtros e dados compartilhados ficam em `contexto.py`.

### 2. Filtros na página em que têm efeito

Não há seletor global. Cada filtro aparece junto do que ele altera, e a chave começa com `filtro_`. `preservar_filtros()` regrava essas chaves a cada execução, para que o valor sobreviva à troca de página (o Streamlit descarta o estado de widgets que não são desenhados). Por isso os widgets não recebem `value`, `default` nem `index`.

A terra indígena escolhida em **Territórios** é a mesma usada como valor inicial em **Comparação territorial**.

O estado vale para a sessão do navegador: recarregar a página ou abrir um endereço direto recomeça com os valores padrão.

### 3. Visões com botões de opção, não abas

Onde há mais de uma visão na mesma página (drenagem ou água; composição, variação ou transições), um `st.radio` horizontal escolhe qual montar. Abas montariam todas.

### 4. Quatro níveis de leitura

| Nível | Conteúdo | Como aparece |
|---|---|---|
| Panorama | Indicadores principais | No topo |
| Exploração | Mapas, gráficos, comparações | Corpo da página, mapa em destaque |
| Detalhamento | Registros, tabelas, exportação | Recolhido |
| Fundamentação | Método, fontes, limitações | Recolhido, ao fim |

As ressalvas necessárias para não interpretar mal um indicador ficam visíveis ao lado dele ("Como ler estes dados"). Só as explicações longas descem para a fundamentação.

O conteúdo de um bloco recolhido ainda é executado no servidor. A tabela de trechos, que pode ter dezenas de milhares de linhas, só é montada quando solicitada.

### 5. Abrangência explícita

Cada página temática mostra **Cobertura nacional** ou **Estudo piloto: nome da terra**. O Panorama nacional conta as terras e a cobertura de cada fonte, usa a Silver territorial no mapa e resume apenas os indicadores nacionais de drenagem e água. Os estudos de cobertura da terra e alertas aparecem como disponíveis, com link, sem números somados ou extrapolados.

### 6. Telas médias

O Streamlit só empilha colunas abaixo de 640 px. Nas páginas de cobertura e alertas, mapa e notas também empilham abaixo de 1200 px, por uma regra CSS sobre `st-key-tv_lado_*`. É o único seletor interno do projeto; se o Streamlit mudar a marcação, as colunas voltam a ficar lado a lado.

## Alternativas descartadas

- **Manter as abas:** não resolve a execução de conteúdo invisível.
- **React ou API própria:** fora do escopo desta fase.
- **Seletor global de terra indígena:** não se aplica às análises nacionais nem aos estudos piloto, que têm seus próprios recortes.

## Telas

Capturas com dados reais a 1440 px, em 30/12/2026:

![Panorama nacional](../imagens/arquitetura-informacao/panorama_1440.png)
![Uso e cobertura da terra](../imagens/arquitetura-informacao/cobertura_1440.png)
![Monitoramento ambiental](../imagens/arquitetura-informacao/alertas_1440.png)

## Consequências

- Uma interação executa apenas a página atual.
- Acrescentar uma página é criar o arquivo em `paginas/` e registrá-lo em `contexto.PAGINAS`; `tests/test_navegacao.py` confere os dois.
- Não há detalhamento por clique em mapa ou indicador.
- Links compartilhados abrem a página, mas não os filtros.
