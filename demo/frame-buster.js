/* chuvas-alerta-api — frame-buster (A7/A39).
   O GitHub Pages não permite header de segurança, então a proteção contra
   framing é este script externo (carregado no <head>, sem defer). A diretiva
   frame-ancestors NUNCA vai para a <meta> CSP (só vale por header). */
if (window.top !== window.self) {
  window.top.location = window.self.location;
}
