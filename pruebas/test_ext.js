const fs = require("fs");
let code = fs.readFileSync(process.argv[2], "utf8");
code = code.replace("navigator.userAgent", "\"Mozilla Edg/130\"");
let enviados = [];
global.fetch = async (url, o) => { enviados.push([url, o.headers, JSON.parse(o.body)]); return {}; };
let tabActual = { url: "https://www.youtube.com/watch?v=x", incognito: false };
const ev = () => ({ addListener() {} });
global.chrome = {
  storage: { local: { get: async () => ({ propios: { "herramienta.cliente.com": "trabajo", "google.com": "trabajo" } }) } },
  tabs: { query: async () => [tabActual], onActivated: ev(), onUpdated: ev() },
  windows: { onFocusChanged: ev(), WINDOW_ID_NONE: -1 },
  alarms: { create() {}, onAlarm: ev() }, runtime: { onStartup: ev(), onInstalled: ev() }
};
eval(code + "\n;global.categoria = categoria; global.informar = informar;");
(async () => {
  const casos = {
    "mail.google.com": "comunicacion", "docs.google.com": "trabajo", "google.com": "trabajo",
    "youtube.com": "video", "m.youtube.com": "video", "linkedin.com": "redes",
    "accenture.sharepoint.com": "trabajo", "claude.ai": "ia", "learn.microsoft.com": "consulta",
    "herramienta.cliente.com": "trabajo", "ejemplo.org": "otro", "teams.microsoft.com": "comunicacion",
    "notyoutube.com": "otro"
  };
  let mal = 0;
  for (const [h, c] of Object.entries(casos)) {
    const r = await categoria(h);
    if (r !== c) { mal++; console.log("FALLA", h, r, "esperaba", c); }
  }
  await informar(true);
  const [url, hdr, body] = enviados[0];
  const okEnvio = url === "http://127.0.0.1:47615/categoria" && hdr["X-Latido"] === "1" &&
                  JSON.stringify(body) === '{"nav":"edge","cat":"video"}';
  if (!okEnvio) { mal++; console.log("FALLA envío", enviados[0]); }
  tabActual = { url: "https://x.com", incognito: true }; enviados = [];
  await informar(true);
  if (enviados.length) { mal++; console.log("FALLA: mandó en incógnito"); }
  console.log(mal ? `${mal} fallas` : `extensión: ${Object.keys(casos).length + 2} OK (solo manda {nav, cat})`);
})();
