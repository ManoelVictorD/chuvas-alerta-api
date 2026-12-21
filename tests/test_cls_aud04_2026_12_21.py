"""Regressão AUD-04/CLS (21/12/2026).

Os alertas e o JSON da consulta inicial entram via fetch em
containers sem altura reservada e empurravam a seção de explicação
(CLS 0,222 em 1440px, 0,259 em 768px). Correção: min-height medido
em .resultados/.json por faixa de largura.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_reserva_de_altura_resultados_e_json():
    css = (ROOT / "demo/styles.css").read_text(encoding="utf-8")
    assert ".resultados{min-height:804px}" in css
    assert ".json{min-height:380px}" in css
    assert "@media (max-width:900px){.resultados{min-height:879px}}" in css
    assert "@media (max-width:560px){.resultados{min-height:1644px}}" in css
