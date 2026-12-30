"""Publicação em lote de uma execução: temporários, rastreabilidade e substituição.

Compartilhado pelos pipelines com várias saídas. A substituição é atômica por
arquivo, não entre arquivos: por isso o relatório final registra o SHA-256 de
cada produto, e os consumidores detectam uma publicação incompleta.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from territorio_vivo.storage.lineage import assert_unchanged, fingerprint, write_json
from territorio_vivo.storage.publish import check_paths


class Execucao:
    """Saídas preparadas de uma execução, ainda não publicadas."""

    def __init__(self, entradas, saidas, pilha: ExitStack, prefixo: str, hash_entradas: bool):
        self._entradas, self._saidas = list(entradas), list(saidas)
        self._pilha, self._prefixo = pilha, prefixo
        self.fila: list[tuple[Path, Path]] = []
        check_paths(self._entradas, self._saidas)
        self.fontes = {p: fingerprint(p, hash_entradas) for p in self._entradas}

    def temporario(self, pasta: Path) -> Path:
        """Diretório temporário no mesmo sistema de arquivos do destino."""
        pasta.mkdir(parents=True, exist_ok=True)
        return Path(self._pilha.enter_context(
            TemporaryDirectory(prefix=f".{self._prefixo}-", dir=pasta)
        ))

    def preparar(self, origem: Path, destino: Path, nomes) -> None:
        """Enfileira os arquivos de `origem` para publicação em `destino`."""
        self.fila += [(origem / nome, destino / nome) for nome in nomes]

    def relatorio_final(self, origem: Path, destino: Path, nome: str, dados: dict) -> None:
        """Acrescenta a `dados` o hash dos produtos de `destino` e publica o relatório por último."""
        dados["produtos"] = {
            alvo.name: fingerprint(temporario, use_hash=True)["sha256"]
            for temporario, alvo in self.fila
            if alvo.parent == destino
        }
        write_json(origem / nome, dados)
        self.fila.append((origem / nome, destino / nome))

    def publicar(self) -> list[Path]:
        """Só substitui os destinos se as fontes não mudaram durante a execução."""
        for caminho, snapshot in self.fontes.items():
            assert_unchanged(caminho, snapshot)
        check_paths(self._entradas, self._saidas)
        for origem, destino in self.fila:
            origem.replace(destino)
        return [destino for _, destino in self.fila]


@contextmanager
def execucao_atomica(
    entradas, saidas, *, prefixo: str, hash_entradas: bool = True
) -> Iterator[Execucao]:
    """Valida os caminhos, identifica as fontes e descarta os temporários ao sair.

    Nada é publicado sem a chamada explícita a `publicar()`.
    """
    with ExitStack() as pilha:
        yield Execucao(entradas, saidas, pilha, prefixo, hash_entradas)
