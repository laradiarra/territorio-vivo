"""Design system: coerência dos tokens, contraste e estados informacionais."""

import sys
import tomllib
from pathlib import Path

import pytest

pytest.importorskip("streamlit", reason="Streamlit é opcional; necessário apenas para a dashboard")

from test_dashboard_hidrografia import APP, _run, project  # noqa: E402, F401

RAIZ = APP.parents[1]


@pytest.fixture
def modulos(monkeypatch):
    monkeypatch.syspath_prepend(str(APP.parent))
    from design_system import components, maps, tokens

    yield tokens, components, maps
    for nome in [n for n in sys.modules if n.startswith("design_system")] + ["ui_comum"]:
        sys.modules.pop(nome, None)


def _contraste(a: str, b: str) -> float:
    def luminancia(cor):
        canais = [int(cor[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, b = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in canais]
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    claro, escuro = sorted((luminancia(a), luminancia(b)), reverse=True)
    return (claro + 0.05) / (escuro + 0.05)


def test_config_do_streamlit_espelha_os_tokens(modulos):
    tokens, _, _ = modulos
    tema = tomllib.loads((RAIZ / ".streamlit/config.toml").read_text(encoding="utf-8"))["theme"]
    esperado = {
        "primaryColor": tokens.ACTION, "backgroundColor": tokens.BACKGROUND,
        "secondaryBackgroundColor": tokens.SURFACE, "textColor": tokens.TEXT_PRIMARY,
        "borderColor": tokens.BORDER, "font": tokens.FONTE_TEXTO, "headingFont": tokens.FONTE_TITULO,
        "codeFont": tokens.FONTE_CODIGO, "baseFontSize": tokens.TAMANHO_TEXTO,
        "metricValueFontSize": f"{tokens.TAMANHO_KPI}px",
        "chartCategoricalColors": list(tokens.CATEGORICAS),
        "greenTextColor": tokens.SUCESSO[0], "greenBackgroundColor": tokens.SUCESSO[1],
        "yellowTextColor": tokens.ATENCAO[0], "yellowBackgroundColor": tokens.ATENCAO[1],
        "redTextColor": tokens.ERRO[0], "redBackgroundColor": tokens.ERRO[1],
        "blueTextColor": tokens.INFORMACAO[0], "blueBackgroundColor": tokens.INFORMACAO[1],
    }
    assert {chave: tema[chave] for chave in esperado} == esperado
    assert tema["sidebar"]["backgroundColor"] == tokens.PRIMARY
    tamanhos = tema["headingFontSizes"]
    assert [tamanhos[0], tamanhos[2], tamanhos[3]] == [
        f"{n}px" for n in (tokens.TAMANHO_PAGINA, tokens.TAMANHO_SECAO, tokens.TAMANHO_COMPONENTE)
    ]


def test_textos_atendem_ao_contraste_minimo(modulos):
    tokens, _, _ = modulos
    pares = [
        (tokens.TEXT_PRIMARY, tokens.BACKGROUND), (tokens.TEXT_SECONDARY, tokens.BACKGROUND),
        (tokens.PRIMARY, tokens.BACKGROUND), ("#FFFFFF", tokens.ACTION),
        (tokens.BACKGROUND, tokens.PRIMARY), (tokens.ACCENT, tokens.PRIMARY),
        tokens.SUCESSO, tokens.ATENCAO, tokens.ERRO, tokens.INFORMACAO, tokens.NEUTRO, tokens.AUSENCIA,
    ]
    assert not [(a, b, round(_contraste(a, b), 2)) for a, b in pares if _contraste(a, b) < 4.5]


def test_variacao_tem_sinal_e_direcao_e_ausencia_nao_vira_zero(modulos):
    _, componentes, _ = modulos
    valores = [componentes.indicador_variacao("v", v, 1, "%", ausente="Não calculável")
               for v in (12.5, -50.0, 0.0, float("nan"), None)]
    assert [(i.valor, i.contexto) for i in valores] == [
        ("+12,5%", "Aumento"), ("-50,0%", "Redução"), ("0,0%", "Sem mudança"),
        ("Não calculável", None), ("Não calculável", None),
    ]


def test_cores_por_periodo_sao_ordenadas_e_distintas(modulos):
    tokens, _, mapas = modulos
    cores = mapas.cores_por_periodo([2025, 2019, 2020, 2021, 2022, 2023, 2024])
    assert list(cores) == list(range(2019, 2026))
    assert tuple(cores.values()) == tokens.RAMPA_PRESSAO
    assert mapas.cores_por_periodo([2020]) == {2020: tokens.RAMPA_PRESSAO[0]}


def test_hidrografia_nunca_processada_difere_de_arquivo_indisponivel(project):  # noqa: F811
    gold = project / "data/gold/hidrografia"
    (gold / "nomenclaturas_hidrograficas.parquet").unlink()
    assert any("Arquivo indisponível" in e.value for e in _run(project).error)

    for produto in gold.glob("*.parquet"):
        produto.unlink()
    app = _run(project)
    assert any("ainda não processada" in i.value for i in app.info)
    assert not app.error
