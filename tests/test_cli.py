from chuvas_alerta.cli import main


def test_cli_ufs(capsys):
    assert main(["ufs"]) == 0
    assert "Belo Horizonte" in capsys.readouterr().out


def test_cli_cep(capsys):
    assert main(["cep", "30130-010"]) == 0
    assert "EXEMPLO" in capsys.readouterr().out


def test_cli_cep_invalido():
    assert main(["cep", "abc"]) == 2


def test_cli_exemplos(capsys):
    assert main(["exemplos"]) == 0
    assert "exemplo-001" in capsys.readouterr().out
