"""
Módulo de resultados de qualidade dos dados.

Responsável por construir resultados padronizados
das avaliações de qualidade, calcular percentuais
de conformidade e determinar o status das avaliações.

Não executa regras sobre os dados, não corrige
registros e não decide se o pipeline deve prosseguir.
"""


def quality_result(
    rule_id: str,
    dimension: str,
    description: str,
    severity: str,
    evaluated: int,
    violations: int,
) -> dict:
    """
    Constrói um resultado padronizado de qualidade.

    Parâmetros:
        rule_id: Identificador único da regra.
        dimension: Dimensão de qualidade avaliada.
        description: Descrição da regra.
        severity: Severidade da regra (ERROR ou WARNING).
        evaluated: Quantidade de elementos avaliados.
        violations: Quantidade de violações identificadas.

    Retorno:
        Dicionário contendo os metadados da regra,
        percentual de conformidade e status da avaliação.

    Exceções:
        ValueError: Quando a severidade ou as
        quantidades informadas são inválidas.
    """

    # Valida a severidade informada.
    if severity not in {"ERROR", "WARNING"}:
        raise ValueError("Severidade inválida.")

    # Impede quantidades negativas.
    if evaluated < 0 or violations < 0:
        raise ValueError(
            "As quantidades não podem ser negativas."
        )

    # Garante a consistência entre avaliações e violações.
    if violations > evaluated:
        raise ValueError(
            "Violações não podem superar "
            "a quantidade avaliada."
        )

    # Calcula o percentual de conformidade.
    # Quando não há avaliações, o percentual é indefinido.
    compliance_pct = (
        (evaluated - violations) / evaluated * 100
        if evaluated > 0
        else None
    )

    # Determina o status da avaliação.
    if evaluated == 0:
        status = "NOT_EVALUATED"

    elif violations == 0:
        status = "PASS"

    elif severity == "ERROR":
        status = "FAIL"

    else:
        status = "WARNING"

    # Retorna o resultado em uma estrutura padronizada.
    return {
        "rule_id": rule_id,
        "dimension": dimension,
        "description": description,
        "severity": severity,
        "evaluated": evaluated,
        "violations": violations,
        "compliance_pct": compliance_pct,
        "status": status,
    }