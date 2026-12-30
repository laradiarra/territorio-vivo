# ADR 004: interatividade analítica da dashboard

- **Situação:** aceita
- **Data:** 30/12/2026

## Contexto

As páginas do [ADR 003](003-arquitetura-da-informacao.md) mostravam mapas e tabelas, mas não permitiam escolher um elemento e examiná-lo: o mapa nacional não levava à terra indígena, um trecho só era aproximado digitando o código e os filtros de alertas mudavam o mapa sem mudar os indicadores.

O piso declarado é o Streamlit 1.51. Nele já existem `st.pydeck_chart` e `st.dataframe` com `on_select`, além de `st.switch_page`. Não foi preciso componente externo, JavaScript próprio nem dependência nova, e nenhum pipeline ou produto Gold mudou.

## Decisões

### 1. A seleção tem um único dono, fora do widget

Os callbacks de mapa e tabela gravam o código escolhido no estado da sessão; a página é desenhada a partir dele. As duas versões tratam a seleção do widget de forma diferente: no 1.51 ela é descartada quando o desenho muda; no 1.69 ela sobrevive e pode ficar órfã.

- A chave do mapa inclui a seleção atual, para que ele nunca guarde uma seleção antiga.
- A chave da tabela inclui os filtros e um contador, que avança quando a seleção vem de outro lugar.
- A terra indígena é identificada pelo código, porque há nomes repetidos.

Todo mapa com seleção tem um caminho sem clique: busca por nome ou código no panorama, campo de código e tabela nos trechos, tabela nos alertas.

### 2. Dois níveis nos alertas

**Período completo** mostra os indicadores da Gold, sem mudança. **Explorar um recorte** tem filtros de ano e zona que afetam os indicadores daquela seção, o mapa, os gráficos, os registros e a exportação.

O recorte não soma áreas de grupos: ele reaplica as funções de `alertas_desmatamento.gold` às interseções escolhidas, unindo as geometrias antes de medir. Um teste confere que o recorte completo reproduz a Gold. Alertas são contados por código, de modo que o alerta presente nas duas zonas conta uma vez.

### 3. Comparações: uma medida por vez

Drenagem e água alternam a medida exibida, com um eixo por gráfico. Zero continua distinto de “sem registro”, e a base zero ou pequena de um percentual aparece em nota.

### 4. Cobertura da terra sem interação sobre o raster

O mapa de mudanças é uma imagem. A escolha de categorias é feita em controles, e os valores vêm das tabelas Gold de transição. Não há tooltip nem clique por pixel.

### 5. Referências apontam para a versão publicada

Os links de método levam aos arquivos do ramo `main` no GitHub. Notas ainda não enviadas ao repositório só aparecem depois do envio.

## Limitações conhecidas

- **Clique em elementos pequenos.** Alertas e trechos têm poucos pixels na tela. O Streamlit não repassa ao deck.gl um raio de tolerância, então pode ser preciso aproximar o mapa ou usar a tabela.
- **Máquinas sem aceleração gráfica.** O deck.gl descarta o clique quando o processamento demora. Em renderização por software, um mapa grande levou cerca de 300 ms e o clique foi ignorado, embora o tooltip aparecesse; com placa de vídeo, levou 4 ms. A tabela e a busca continuam funcionando.
- **Testes automatizados.** O `AppTest` não clica em mapas nem em tabelas. Os testes simulam o valor que o widget entregaria; o clique real foi conferido no navegador.
- **1999→2000 na série de água.** A queda do total nacional está registrada como [questão metodológica em aberto](../poc-003-agua.md), sem causa atribuída.

## Alternativas descartadas

- **Componente de mapa de terceiros:** daria mais controle sobre o clique, ao custo de uma dependência e de JavaScript fora do Streamlit.
- **Somar as áreas anuais já calculadas:** contaria duas vezes as sobreposições entre anos.

## Verificação

Os percursos de exploração territorial, comparação e investigação ambiental foram executados no Edge sem interface, com placa de vídeo, no Streamlit 1.69 e no 1.51. Os cliques nos mapas usam o gesto de toque gerado pelo navegador, não um mouse físico. Capturas do 1.69:

- Território: [seleção no mapa nacional](../imagens/interatividade/1_panorama_selecao.png), [trecho pelo mapa](../imagens/interatividade/2_territorio_trecho.png), [trecho pela tabela](../imagens/interatividade/3_territorio_tabela.png)
- Comparação: [drenagem](../imagens/interatividade/4_comparacao_drenagem.png), [superfície de água](../imagens/interatividade/5_comparacao_agua.png)
- Ambiente: [alerta selecionado](../imagens/interatividade/6_alerta_selecionado.png), [recorte filtrado](../imagens/interatividade/7_alertas_filtrados.png), [categorias de cobertura](../imagens/interatividade/8_cobertura_categorias.png)
