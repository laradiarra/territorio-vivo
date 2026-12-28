# Dashboard local de hidrografia

## Requisitos

Ative o ambiente virtual do projeto e instale o Streamlit:

```powershell
python -m pip install "streamlit>=1.40,<2"
```

O pacote do Streamlit instala PyDeck, que desenha o mapa. O projeto já inclui GeoPandas e PyArrow.

## Executar

Na raiz do projeto:

```powershell
python -m streamlit run dashboards/app_hidrografia.py
```

O navegador abre o dashboard. Se não abrir sozinho, use o endereço que o Streamlit mostrar no terminal, normalmente `http://localhost:8501`.

## Dados esperados

O dashboard usa as saídas da PoC 002 e a Silver territorial da PoC 001:

- `data/gold/hidrografia/indicadores_hidrograficos.parquet`
- `data/gold/hidrografia/hidrografia_territorial.parquet`
- `data/gold/hidrografia/nomenclaturas_hidrograficas.parquet`
- `data/silver/territorio/terras_indigenas.parquet`

Ele filtra uma TI por vez, mostra os indicadores e rótulos e desenha seus trechos sobre o limite territorial. Linhas de costa foram excluídas das métricas na etapa Gold.

O código não reexecuta o pipeline. Para atualizar o dashboard, execute primeiro `python -m territorio_vivo.hidrografia`.

## Limites de interpretação

"Sem drenagem mapeada" descreve a interseção encontrada na BHO6; não é prova de ausência de água. A quantidade de rótulos não equivale à quantidade de rios distintos. A densidade de drenagem é uma razão entre extensão linear cartografada e área territorial, não um indicador de dependência econômica nem de disponibilidade hídrica. A camada de linhas não permite calcular área de água em km².
