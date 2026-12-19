"""Regressão do alerta CodeQL js/file-system-race (#33 em scripts/visual-qa-check.mjs).

O servidor local de QA checava existência/tipo pelo caminho e depois
lia o mesmo caminho: entre a checagem e a leitura o arquivo podia ser
trocado (TOCTOU). A leitura correta abre uma vez com O_NOFOLLOW,
confere o tipo pelo descritor e lê do mesmo fd.
"""

import pathlib
import re

RAIZ = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = RAIZ / "scripts/visual-qa-check.mjs"


def test_file_system_race_leitura_por_fd_sem_checagem_previa():
    codigo = SCRIPT.read_text(encoding="utf-8")
    assert "O_NOFOLLOW" in codigo
    assert "fstatSync(fd).isFile()" in codigo
    # Nenhuma checagem de caminho seguida de leitura do mesmo caminho.
    assert not re.search(r"existsSync\([^)]*\)[^\n]*readFileSync", codigo)
    assert "statSync(arquivo)" not in codigo
    assert "readFileSync(arquivo)" not in codigo
