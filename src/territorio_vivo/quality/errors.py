"""Exceções de qualidade compartilhadas entre as camadas."""


class QualityError(ValueError):
    """Os insumos ou resultados violam o contrato de qualidade da camada."""
