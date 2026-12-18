const VALIDAS = ["trabajo", "ia", "comunicacion", "consulta", "video", "redes", "noticias", "compras", "otro"];
const lista = document.getElementById("lista");
const ok = document.getElementById("ok");

chrome.storage.local.get("propios").then(({ propios = {} }) => {
  lista.value = Object.entries(propios).map(([d, c]) => `${d} = ${c}`).join("\n");
});

document.getElementById("guardar").addEventListener("click", async () => {
  const propios = {};
  const malas = [];
  for (const linea of lista.value.split("\n")) {
    if (!linea.trim()) continue;
    const [d, c] = linea.split("=").map((x) => (x || "").trim().toLowerCase());
    const dom = d.replace(/^https?:\/\//, "").replace(/^www\./, "").split("/")[0];
    if (dom && VALIDAS.includes(c)) propios[dom] = c;
    else malas.push(linea.trim());
  }
  await chrome.storage.local.set({ propios });
  ok.textContent = malas.length
    ? `Guardado. No entendí: ${malas.join(" · ")}`
    : `Guardado (${Object.keys(propios).length} sitios).`;
});
