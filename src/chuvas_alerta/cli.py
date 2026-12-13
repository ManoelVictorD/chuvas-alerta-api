"""CLI do chuvas-alerta-api: cep, municipio, uf, exemplos, ufs e servidor."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone

from .core.consulta import (
    EntradaInvalida,
    buscar_municipios,
    filtrar,
    municipio_por_cep,
    normalizar_cep,
    normalizar_uf,
    situacao,
)
from .core.dados import ALERTAS_EXEMPLO, MUNICIPIOS, UFS


def _mostrar(alertas: list[dict]) -> int:
    print("Fonte: EXEMPLO (dados fictícios de demonstração — não são alertas reais).")
    if not alertas:
        print("Nenhum alerta vigente no dataset de exemplo para esse filtro.")
        return 0
    for a in alertas:
        print(f"[{a['severidade_rotulo']}] {a['titulo']} — até {a['fim']}")
        print(f"  {a['descricao']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="chuvas-alerta-api", description="Alertas de chuva por CEP/município/UF."
    )
    sub = parser.add_subparsers(dest="comando")
    p_cep = sub.add_parser("cep", help="alertas para um CEP")
    p_cep.add_argument("cep")
    p_mun = sub.add_parser("municipio", help="alertas para um município")
    p_mun.add_argument("nome")
    p_mun.add_argument("--uf", default=None)
    p_uf = sub.add_parser("uf", help="alertas para uma UF")
    p_uf.add_argument("uf")
    sub.add_parser("exemplos", help="mostra o dataset de exemplo (fictício)")
    sub.add_parser("ufs", help="lista as UFs e municípios cobertos no exemplo")
    p_srv = sub.add_parser("servidor", help="sobe a API HTTP")
    p_srv.add_argument("--porta", type=int, default=8000)
    args = parser.parse_args(argv)
    try:
        if args.comando == "cep":
            mun = municipio_por_cep(normalizar_cep(args.cep))
            if mun is None:
                print("CEP fora dos municípios do exemplo. Alerta oficial: SMS 40199.")
                return 0
            print(f"{mun.nome}/{mun.uf} (IBGE {mun.codigo_ibge})")
            return _mostrar(filtrar(ALERTAS_EXEMPLO, municipio_ibge=mun.codigo_ibge))
        if args.comando == "municipio":
            achados = buscar_municipios(args.nome, normalizar_uf(args.uf) if args.uf else None)
            if not achados:
                print("Município não encontrado no exemplo.")
                return 1
            # Todos os achados (não só o 1º), sem duplicar alerta.
            resultado: list[dict] = []
            vistos: set[str] = set()
            for mun in achados:
                print(f"{mun.nome}/{mun.uf} (IBGE {mun.codigo_ibge})")
                for alerta in filtrar(ALERTAS_EXEMPLO, municipio_ibge=mun.codigo_ibge):
                    if alerta["id"] not in vistos:
                        vistos.add(alerta["id"])
                        resultado.append(alerta)
            return _mostrar(resultado)
        if args.comando == "uf":
            return _mostrar(filtrar(ALERTAS_EXEMPLO, uf=normalizar_uf(args.uf)))
        if args.comando == "exemplos":
            agora = datetime.now(timezone.utc)
            print(
                json.dumps(
                    [a.para_dict(situacao(a, agora)) for a in ALERTAS_EXEMPLO],
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 0
        if args.comando == "ufs":
            print("UFs:", " ".join(sorted(UFS)))
            for m in MUNICIPIOS:
                print(
                    f"{m.uf}  {m.nome}  IBGE {m.codigo_ibge}  CEP {m.faixa_cep[0]}–{m.faixa_cep[1]}"
                )
            return 0
    except EntradaInvalida as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 2
    if args.comando == "servidor":
        import uvicorn

        uvicorn.run("chuvas_alerta.app:create_app", factory=True, host="127.0.0.1", port=args.porta)
        return 0
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
