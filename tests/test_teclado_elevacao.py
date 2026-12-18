"""Teclado em uso (ESP-16): skip link, foco visível, movimento reduzido
e lang no HTML servido — reprova se regredir."""

from pathlib import Path

HTML = (Path(__file__).resolve().parents[1] / "demo/elevacao-a11y.css").read_text(encoding="utf-8") + (Path(__file__).resolve().parents[1] / "demo/index.html").read_text(encoding="utf-8")


def test_skip_link_e_foco_visivel():
    assert "skip-link" in HTML
    assert ":focus-visible" in HTML


def test_movimento_reduzido_e_lang():
    assert "prefers-reduced-motion" in HTML
    assert 'lang="pt-BR"' in HTML
