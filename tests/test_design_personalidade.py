from pathlib import Path


def test_personalidade_onda3():
    css = (Path(__file__).resolve().parents[1] / "demo/styles.css").read_text(
        encoding="utf-8"
    )
    assert "Personalidade onda 3" in css and "nuvem de chuva" in css
