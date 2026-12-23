"""
Testes automatizados do módulo de extração.

Responsável por verificar se as funções de leitura
se comportam conforme seus contratos.
"""

import pytest

from territorio_vivo.ingestion.extract import read_vector_file


def test_read_nonexistent_file(tmp_path):
    """Verifica o tratamento de arquivos inexistentes."""

    path = tmp_path / "inexistente.shp"

    with pytest.raises(FileNotFoundError):
        read_vector_file(path)