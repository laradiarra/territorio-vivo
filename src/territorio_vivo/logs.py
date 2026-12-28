"""Configuração de logging das interfaces de linha de comando."""

import logging

LOG_FORMAT = "%(asctime)s | %(levelname)s | %(message)s"


def configurar_logging() -> None:
    """Deve ser chamada apenas pelos pontos de entrada, nunca pelos módulos de domínio."""
    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
