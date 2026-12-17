"use strict";
/* chuvas-alerta-api — explorador: consulta simulada no navegador sobre o
   dataset de exemplo (demo-data.json). Nenhum dado sai desta página. */

var PESO = { perigo_potencial: 1, perigo: 2, grande_perigo: 3 };
var UF_IBGE = { RO:"11",AC:"12",AM:"13",RR:"14",PA:"15",AP:"16",TO:"17",MA:"21",
  PI:"22",CE:"23",RN:"24",PB:"25",PE:"26",AL:"27",SE:"28",BA:"29",MG:"31",
  ES:"32",RJ:"33",SP:"35",PR:"41",SC:"42",RS:"43",MS:"50",MT:"51",GO:"52",DF:"53" };
var dados = null;
var consultas = 0;

function el(id) { return document.getElementById(id); }
function semAcento(s) {
  return s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
}
function texto(tag, classe, conteudo) {
  var n = document.createElement(tag);
  if (classe) { n.className = classe; }
  n.textContent = conteudo;
  return n;
}

function municipioPorCep(cep8) {
  var prefixo = cep8.slice(0, 5);
  for (var i = 0; i < dados.municipios.length; i++) {
    var m = dados.municipios[i];
    if (m.faixa_cep[0] <= prefixo && prefixo <= m.faixa_cep[1]) { return m; }
  }
  return null;
}

function situacao(a, agora) {
  if (agora < new Date(a.inicio)) { return "futuro"; }
  if (agora > new Date(a.fim)) { return "encerrado"; }
  return "vigente";
}

function filtrar(filtro) {
  if (filtro.vazio) { return []; } /* CEP fora da cobertura: lista vazia */
  var agora = new Date();
  var resultado = dados.alertas.filter(function (a) {
    if (situacao(a, agora) !== "vigente") { return false; }
    if (filtro.municipio &&
        a.municipios_ibge.indexOf(filtro.municipio.codigo_ibge) < 0) { return false; }
    if (filtro.uf && !a.municipios_ibge.some(function (c) {
      return c.slice(0, 2) === UF_IBGE[filtro.uf];
    })) { return false; }
    if (filtro.severidade && PESO[a.severidade] < PESO[filtro.severidade]) { return false; }
    return true;
  });
  resultado.sort(function (a, b) { return PESO[b.severidade] - PESO[a.severidade]; });
  return resultado;
}

function mostrar(rota, filtro, extra) {
  consultas += 1;
  el("contador-consultas").textContent = String(consultas);
  el("rota-atual").textContent = rota;
  var alertas = filtrar(filtro);
  var caixa = el("resultados");
  caixa.textContent = "";
  el("mensagem").textContent = alertas.length
    ? alertas.length + " alerta(s) de exemplo encontrado(s)."
    : "Nenhum alerta de exemplo para esse filtro. (Na vida real: SMS 40199.)";
  alertas.forEach(function (a) {
    var cartao = document.createElement("article");
    cartao.className = "cartao " + a.severidade;
    cartao.appendChild(texto("h3", "", a.titulo));
    var linha = document.createElement("p");
    linha.appendChild(texto("span", "etiqueta", a.severidade_rotulo));
    linha.appendChild(texto("span", "etiqueta exemplo", "EXEMPLO — não é alerta real"));
    linha.appendChild(texto("span", "etiqueta", a.fonte_orgao));
    cartao.appendChild(linha);
    cartao.appendChild(texto("p", "", a.descricao));
    var fmtData = function (iso) {
      var d = new Date(iso);
      return isNaN(d.getTime()) ? iso : d.toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
    };
    cartao.appendChild(texto("p", "mono",
      "Vigência (exemplo): " + fmtData(a.inicio) + " até " + fmtData(a.fim) +
      (a.chuva_estimada ? " · Chuva: " + a.chuva_estimada : "")));
    var lista = document.createElement("ul");
    a.recomendacoes.forEach(function (r) { lista.appendChild(texto("li", "", r)); });
    cartao.appendChild(lista);
    caixa.appendChild(cartao);
  });
  var agora = new Date();
  var resposta = {
    fonte: "exemplo", dados_de_exemplo: true, dataset: dados.dataset,
    quantidade: alertas.length,
    alertas: alertas.map(function (a) {
      var copia = {}; Object.keys(a).forEach(function (k) { copia[k] = a[k]; });
      copia.situacao = situacao(a, agora); return copia;
    })
  };
  Object.keys(extra || {}).forEach(function (k) { resposta[k] = extra[k]; });
  el("json").textContent = JSON.stringify(resposta, null, 2);
}

function consultar() {
  var cep = el("cep").value.trim();
  var nome = el("municipio").value.trim();
  var uf = el("uf").value;
  var severidade = el("severidade").value;
  if (cep) {
    var digitos = cep.replace(/\D/g, "");
    if (digitos.length !== 8) {
      el("mensagem").textContent = "CEP inválido: informe 8 dígitos, com ou sem hífen.";
      return;
    }
    var mun = municipioPorCep(digitos);
    mostrar("GET /v1/alertas/cep/" + digitos,
      mun ? { municipio: mun, severidade: severidade } : { vazio: true },
      { cep: digitos, municipio: mun });
    if (!mun) {
      el("mensagem").textContent =
        "CEP fora dos municípios do exemplo. Alerta oficial: SMS com o CEP para 40199.";
    }
    return;
  }
  if (nome) {
    var achado = dados.municipios.filter(function (m) {
      return semAcento(m.nome).indexOf(semAcento(nome)) >= 0 && (!uf || m.uf === uf);
    })[0];
    if (!achado) {
      el("mensagem").textContent = "Município não encontrado no dataset de exemplo.";
      return;
    }
    mostrar("GET /v1/alertas/municipio/" + encodeURIComponent(nome),
      { municipio: achado, severidade: severidade }, { municipio: achado });
    return;
  }
  mostrar("GET /v1/alertas" + (uf ? "?uf=" + uf : ""),
    { uf: uf, severidade: severidade }, { uf: uf || null });
}

fetch("demo-data.json")
  .then(function (r) { return r.json(); })
  .then(function (json) {
    dados = json;
    /* Datas do exemplo deslocadas para hoje: a demo não "expira" nem
       mostra alerta encerrado como atual (auditoria 13/12, importante 5). */
    var referencia = new Date("2026-12-13T12:00:00-03:00").getTime();
    var deslocamento = Date.now() - referencia;
    dados.alertas.forEach(function (a) {
      a.inicio = new Date(new Date(a.inicio).getTime() + deslocamento).toISOString();
      a.fim = new Date(new Date(a.fim).getTime() + deslocamento).toISOString();
    });
    var agora = new Date();
    el("contador-alertas").textContent = String(
      dados.alertas.filter(function (a) { return situacao(a, agora) === "vigente"; }).length);
    el("contador-municipios").textContent = String(dados.municipios.length);
    el("botao-consultar").addEventListener("click", consultar);
    document.querySelectorAll(".atalhos button").forEach(function (b) {
      b.addEventListener("click", function () {
        el("cep").value = b.getAttribute("data-cep") || "";
        el("municipio").value = "";
        el("uf").value = b.getAttribute("data-uf") || "";
        el("severidade").value = "";
        consultar();
      });
    });
    mostrar("GET /v1/alertas", {}, { uf: null });
    consultas = 0;
    el("contador-consultas").textContent = "0";
    document.getElementById("carregando-inicial")?.remove();
  })
  .catch(function () {
    el("mensagem").textContent = "Não foi possível carregar o dataset de exemplo.";
    document.getElementById("carregando-inicial")?.remove();
  });
