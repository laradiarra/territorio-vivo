# ADR 002 — Publicação em lote e rastreabilidade das execuções

**Status:** adotado na consolidação da fase 1
**Data:** 29/12/2026

## Contexto

As PoCs 002 a 005 publicam vários arquivos por execução. Cada uma repetia a mesma sequência (proteger as fontes, gerar em temporários, conferir se as fontes mudaram, substituir os destinos). A substituição é atômica por arquivo: uma interrupção no meio podia misturar produtos de execuções diferentes sem que nada acusasse.

## Decisão

- Concentrar a sequência em `storage/execucao.py`, usado pelos quatro pipelines. A PoC 001, com uma única saída Silver, permanece como está.
- Registrar no relatório final, publicado por último, o SHA-256 de cada produto da sua pasta (`produtos`).
- Fazer a dashboard comparar esses hashes e o do limite territorial, e avisar quando divergirem.

## Alternativas

- **Publicar por troca de diretório inteiro:** daria atomicidade entre arquivos, mas mudaria o leiaute lido pelos consumidores e não é atômica no Windows quando o destino existe.
- **Banco de dados com transações:** resolve o problema, mas acrescenta infraestrutura que a fase experimental não justifica.

## Consequências

- Uma publicação incompleta passa a ser **detectada**, não evitada.
- A proteção vale para os produtos listados em cada relatório. A Silver das PoCs 004 e 005 não é conferida pela dashboard.
- Relatórios antigos, sem `produtos`, não geram aviso.
- Continua sem bloqueio contra duas execuções simultâneas no mesmo destino.
