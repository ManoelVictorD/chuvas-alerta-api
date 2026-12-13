"""Dataset de EXEMPLO versionado (nunca apresentado como alerta real).

Os alertas abaixo são fictícios, criados para demonstrar o formato da API.
Toda resposta que usa este dataset carrega ``fonte: "exemplo"`` e o aviso
``dados_de_exemplo: true``. Alerta real só vem do cliente da fonte pública
(``fonte_inmet.py``) quando há rede e a fonte responde.
"""

from __future__ import annotations

from dataclasses import dataclass, field

VERSAO_DATASET = "exemplo-2026-12-13.1"

SEVERIDADES = ("perigo_potencial", "perigo", "grande_perigo")
ROTULO_SEVERIDADE = {
    "perigo_potencial": "Perigo potencial (amarelo)",
    "perigo": "Perigo (laranja)",
    "grande_perigo": "Grande perigo (vermelho)",
}
PESO_SEVERIDADE = {"perigo_potencial": 1, "perigo": 2, "grande_perigo": 3}

UFS = frozenset(
    "AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO".split()
)

# Código IBGE da UF = 2 primeiros dígitos do código IBGE do município.
# É assim que o filtro por UF cobre a fonte real inteira (município do
# interior incluído), sem depender da lista de exemplo (auditoria B7).
UF_CODIGO_IBGE = {
    "RO": "11",
    "AC": "12",
    "AM": "13",
    "RR": "14",
    "PA": "15",
    "AP": "16",
    "TO": "17",
    "MA": "21",
    "PI": "22",
    "CE": "23",
    "RN": "24",
    "PB": "25",
    "PE": "26",
    "AL": "27",
    "SE": "28",
    "BA": "29",
    "MG": "31",
    "ES": "32",
    "RJ": "33",
    "SP": "35",
    "PR": "41",
    "SC": "42",
    "RS": "43",
    "MS": "50",
    "MT": "51",
    "GO": "52",
    "DF": "53",
}


@dataclass(frozen=True)
class Municipio:
    nome: str
    uf: str
    codigo_ibge: str
    faixa_cep: tuple[str, str]  # prefixos de 5 dígitos, inclusivos


# Municípios cobertos pelo dataset de exemplo. Faixas de CEP DA CAPITAL
# (não da região metropolitana — B7: 61600 é Caucaia/CE, não Fortaleza;
# 88100 é São José/SC, não Florianópolis). CEP de município vizinho cai
# fora da cobertura e a resposta diz isso, em vez de atribuir à capital.
MUNICIPIOS: tuple[Municipio, ...] = (
    Municipio("Belo Horizonte", "MG", "3106200", ("30000", "31999")),
    Municipio("São Paulo", "SP", "3550308", ("01000", "05999")),
    Municipio("Rio de Janeiro", "RJ", "3304557", ("20000", "23799")),
    Municipio("Curitiba", "PR", "4106902", ("80000", "82999")),
    Municipio("Porto Alegre", "RS", "4314902", ("90000", "91999")),
    Municipio("Salvador", "BA", "2927408", ("40000", "42599")),
    Municipio("Recife", "PE", "2611606", ("50000", "52999")),
    Municipio("Fortaleza", "CE", "2304400", ("60000", "61599")),
    Municipio("Goiânia", "GO", "5208707", ("74000", "74899")),
    Municipio("Florianópolis", "SC", "4205407", ("88000", "88099")),
)


@dataclass(frozen=True)
class Alerta:
    id: str
    titulo: str
    tipo: str  # chuvas_intensas | tempestade | acumulado_chuva | vendaval
    severidade: str
    fonte_orgao: str  # INMET | Defesa Civil (no exemplo: órgão simulado)
    inicio: str  # ISO 8601 com fuso
    fim: str
    municipios: tuple[str, ...]  # códigos IBGE
    descricao: str
    recomendacoes: tuple[str, ...] = field(default_factory=tuple)
    chuva_mm_h: str = ""
    exemplo: bool = True

    def para_dict(self, situacao: str) -> dict:
        return {
            "id": self.id,
            "titulo": self.titulo,
            "tipo": self.tipo,
            "severidade": self.severidade,
            "severidade_rotulo": ROTULO_SEVERIDADE[self.severidade],
            "fonte_orgao": self.fonte_orgao,
            "inicio": self.inicio,
            "fim": self.fim,
            "situacao": situacao,
            "municipios_ibge": list(self.municipios),
            "descricao": self.descricao,
            "recomendacoes": list(self.recomendacoes),
            "chuva_estimada": self.chuva_mm_h,
            "dados_de_exemplo": self.exemplo,
        }


_RECOMENDACOES_CHUVA = (
    "Evite enfrentar o mau tempo e áreas alagadas.",
    "Não se abrigue debaixo de árvores em rajadas de vento.",
    "Em emergência, ligue 199 (Defesa Civil) ou 193 (Bombeiros).",
)

# Alertas FICTÍCIOS de exemplo — datas fixas para o histórico ser testável.
ALERTAS_EXEMPLO: tuple[Alerta, ...] = (
    Alerta(
        id="exemplo-001",
        titulo="Chuvas intensas (exemplo)",
        tipo="chuvas_intensas",
        severidade="perigo",
        fonte_orgao="INMET (simulado no exemplo)",
        inicio="2026-12-13T00:00:00-03:00",
        fim="2026-12-14T23:59:00-03:00",
        municipios=("3106200", "3550308"),
        descricao="Alerta fictício de demonstração: chuva forte com risco de alagamentos.",
        recomendacoes=_RECOMENDACOES_CHUVA,
        chuva_mm_h="30 a 60 mm/h ou 50 a 100 mm/dia (valores de exemplo)",
    ),
    Alerta(
        id="exemplo-002",
        titulo="Tempestade (exemplo)",
        tipo="tempestade",
        severidade="perigo_potencial",
        fonte_orgao="INMET (simulado no exemplo)",
        inicio="2026-12-13T00:00:00-03:00",
        fim="2026-12-13T23:59:00-03:00",
        municipios=("3304557", "4106902", "4205407"),
        descricao="Alerta fictício de demonstração: tempestade com granizo possível.",
        recomendacoes=_RECOMENDACOES_CHUVA,
        chuva_mm_h="20 a 30 mm/h ou até 50 mm/dia (valores de exemplo)",
    ),
    Alerta(
        id="exemplo-003",
        titulo="Acumulado de chuva (exemplo)",
        tipo="acumulado_chuva",
        severidade="grande_perigo",
        fonte_orgao="Defesa Civil (simulada no exemplo)",
        inicio="2026-12-12T00:00:00-03:00",
        fim="2026-12-15T23:59:00-03:00",
        municipios=("2611606", "2927408"),
        descricao="Alerta fictício de demonstração: acumulado alto, risco de deslizamento.",
        recomendacoes=_RECOMENDACOES_CHUVA
        + ("Observe sinais de deslizamento em encostas e saia do local se houver risco.",),
        chuva_mm_h="acima de 100 mm/dia (valor de exemplo)",
    ),
    Alerta(
        id="exemplo-004",
        titulo="Vendaval (exemplo, já encerrado)",
        tipo="vendaval",
        severidade="perigo_potencial",
        fonte_orgao="INMET (simulado no exemplo)",
        inicio="2026-12-01T00:00:00-03:00",
        fim="2026-12-02T23:59:00-03:00",
        municipios=("4314902", "5208707", "2304400"),
        descricao="Alerta fictício encerrado, mantido para demonstrar o histórico.",
        recomendacoes=_RECOMENDACOES_CHUVA,
        chuva_mm_h="",
    ),
)
