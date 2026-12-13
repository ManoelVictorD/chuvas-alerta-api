import json
import re
from pathlib import Path

DEMO = Path(__file__).resolve().parent.parent / "demo"


def test_demo_sem_http_externo():
    html = (DEMO / "index.html").read_text(encoding="utf-8")
    js = (DEMO / "app.js").read_text(encoding="utf-8")
    assert "http://" not in html and "http://" not in js
    assert "frame-ancestors" not in html
    assert "Content-Security-Policy" in html
    assert "console." not in js
    assert not re.search(r'<script[^>]*src="http', html)
    assert (DEMO / ".nojekyll").exists()
    assert (DEMO / ".well-known" / "security.txt").exists()
    assert (DEMO / "favicon.svg").exists()


def test_paleta_propria():
    css = (DEMO / "styles.css").read_text(encoding="utf-8").lower()
    assert "#23272e" in css and "#38bdf8" in css and "#dc2626" in css
    for proibida in ("#0a1628", "#00d4b8", "#ffb020"):
        assert proibida not in css


def test_dataset_rotulado():
    dados = json.loads((DEMO / "demo-data.json").read_text(encoding="utf-8"))
    assert dados["dados_de_exemplo"] is True
    assert all(a["dados_de_exemplo"] for a in dados["alertas"])
    html = (DEMO / "index.html").read_text(encoding="utf-8")
    assert "fictícios" in html and "40199" in html
