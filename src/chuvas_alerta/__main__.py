"""python -m chuvas_alerta -> CLI (nunca sobe servidor sem pedir)."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
