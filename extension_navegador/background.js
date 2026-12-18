// Latido · tipo de sitio
// Mira el dominio de la pestaña activa ACÁ ADENTRO, lo convierte en una categoría con la lista
// de abajo (o la tuya, en Opciones) y le manda a Latido SOLO la categoría, a 127.0.0.1.
// La dirección, el dominio y el título nunca salen del navegador. En InPrivate/incógnito no manda nada.

const PUERTO = 47615;
const NAV = navigator.userAgent.includes("Edg/") ? "edge" : "chrome";

// dominio -> categoría (gana el más específico: mail.google.com antes que google.com)
const BASE = {
  trabajo: [
    "accenture.com", "accenture.net", "sharepoint.com", "office.com", "office365.com",
    "microsoft365.com", "onedrive.live.com", "powerbi.com", "dynamics.com", "azure.com",
    "portal.azure.com", "visualstudio.com", "dev.azure.com", "github.com", "gitlab.com",
    "bitbucket.org", "atlassian.net", "atlassian.com", "jira.com", "service-now.com",
    "servicenow.com", "salesforce.com", "force.com", "workday.com", "sap.com", "netskope.com",
    "goskope.com", "docs.google.com", "drive.google.com", "sheets.google.com", "slides.google.com",
    "notion.so", "miro.com", "figma.com", "canva.com", "trello.com", "asana.com", "monday.com",
    "smartsheet.com", "lucid.app", "box.com", "dropbox.com", "aws.amazon.com", "console.aws.amazon.com",
    "cloud.google.com", "localhost", "127.0.0.1"
  ],
  ia: [
    "claude.ai", "anthropic.com", "chatgpt.com", "openai.com", "gemini.google.com",
    "copilot.microsoft.com", "m365.cloud.microsoft", "perplexity.ai", "poe.com", "mistral.ai",
    "huggingface.co", "notebooklm.google.com", "deepseek.com"
  ],
  comunicacion: [
    "outlook.office.com", "outlook.office365.com", "outlook.live.com", "outlook.cloud.microsoft",
    "teams.microsoft.com", "teams.cloud.microsoft", "teams.live.com", "mail.google.com",
    "chat.google.com", "meet.google.com", "web.whatsapp.com", "slack.com", "app.slack.com",
    "zoom.us", "webex.com", "web.telegram.org", "discord.com", "calendar.google.com"
  ],
  consulta: [
    "google.com", "google.com.ar", "bing.com", "duckduckgo.com", "learn.microsoft.com",
    "support.microsoft.com", "techcommunity.microsoft.com", "stackoverflow.com",
    "stackexchange.com", "wikipedia.org", "developer.mozilla.org", "docs.python.org",
    "pypi.org", "npmjs.com", "medium.com", "dev.to", "w3schools.com", "translate.google.com",
    "deepl.com", "wordreference.com", "rae.es", "arxiv.org", "coursera.org", "udemy.com"
  ],
  video: [
    "youtube.com", "youtu.be", "netflix.com", "twitch.tv", "vimeo.com", "disneyplus.com",
    "primevideo.com", "max.com", "hbomax.com", "paramountplus.com", "star.com", "crunchyroll.com",
    "flow.com.ar", "dailymotion.com", "kick.com", "open.spotify.com"
  ],
  redes: [
    "facebook.com", "instagram.com", "x.com", "twitter.com", "tiktok.com", "reddit.com",
    "linkedin.com", "threads.net", "bsky.app", "pinterest.com", "tumblr.com"
  ],
  noticias: [
    "clarin.com", "lanacion.com.ar", "infobae.com", "pagina12.com.ar", "perfil.com",
    "ambito.com", "cronista.com", "tn.com.ar", "eldiarioar.com", "bbc.com", "cnn.com",
    "elpais.com", "nytimes.com", "theguardian.com", "reuters.com", "news.google.com",
    "xataka.com", "theverge.com", "techcrunch.com", "ole.com.ar", "espn.com.ar"
  ],
  compras: [
    "mercadolibre.com.ar", "mercadolibre.com", "mercadopago.com.ar", "amazon.com", "aliexpress.com",
    "ebay.com", "temu.com", "shein.com", "tiendamia.com", "fravega.com", "garbarino.com"
  ]
};
const VALIDAS = new Set([...Object.keys(BASE), "otro"]);

function dominio(url) {
  try {
    const u = new URL(url);
    if (u.protocol !== "http:" && u.protocol !== "https:") return null;
    return u.hostname.toLowerCase().replace(/^www\./, "");
  } catch (e) {
    return null;
  }
}

function coincide(host, d) {
  d = d.split("/")[0];
  return host === d || host.endsWith("." + d);
}

async function categoria(host) {
  const { propios = {} } = await chrome.storage.local.get("propios");
  let mejor = null, largo = -1;
  const probar = (d, c) => {
    if (coincide(host, d) && d.length > largo) { mejor = c; largo = d.length; }
  };
  for (const [c, lista] of Object.entries(BASE)) for (const d of lista) probar(d, c);
  // los tuyos ganan a los de fábrica si son igual de específicos
  for (const [d, c] of Object.entries(propios)) {
    if (VALIDAS.has(c) && coincide(host, d) && d.length >= largo) { mejor = c; largo = d.length; }
  }
  return mejor || "otro";
}

let ultima = null, ultimoEnvio = 0;

async function informar(forzar) {
  let tab;
  try {
    [tab] = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
  } catch (e) {
    return;
  }
  if (!tab || tab.incognito) return;
  const host = dominio(tab.url || tab.pendingUrl || "");
  const cat = host ? await categoria(host) : "otro";
  if (!forzar && cat === ultima && Date.now() - ultimoEnvio < 25000) return;
  ultima = cat;
  ultimoEnvio = Date.now();
  try {
    await fetch(`http://127.0.0.1:${PUERTO}/categoria`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Latido": "1" },
      body: JSON.stringify({ nav: NAV, cat })
    });
  } catch (e) {
    // Latido cerrado: no pasa nada, se reintenta en el próximo cambio o en 30 s
  }
}

chrome.tabs.onActivated.addListener(() => informar(false));
chrome.tabs.onUpdated.addListener((id, cambio, tab) => {
  if (cambio.url && tab.active) informar(false);
});
chrome.windows.onFocusChanged.addListener((w) => {
  if (w !== chrome.windows.WINDOW_ID_NONE) informar(false);
});
chrome.alarms.create("latido", { periodInMinutes: 0.5 });
chrome.alarms.onAlarm.addListener(() => informar(true));
chrome.runtime.onStartup.addListener(() => informar(true));
chrome.runtime.onInstalled.addListener(() => informar(true));
