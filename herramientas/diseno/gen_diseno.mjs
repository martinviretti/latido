// Arma docs/diseno.html a partir de docs/resumen_diseno.md (la fuente es el .md: se edita ahí).
// - Los diagramas Mermaid se dibujan al abrir la página, con docs/vendor/mermaid.min.js (anda sin internet).
// - Un comentario <!-- pasos ... --> después de un diagrama lo hace recorrible paso a paso:
//     A, B | texto          (flujos y estados: ids de los nodos)
//     #1-4 | texto          (secuencias: números de mensaje)
// - Los nombres de código entre backticks (`Control._avisos`, `ia.py`) se enlazan a su línea en GitHub.
// Uso:  cd herramientas\diseno ; npm install ; node gen_diseno.mjs
import fs from "node:fs";
import path from "node:path";
import { execSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { marked } from "marked";

const AQUI = path.dirname(fileURLToPath(import.meta.url));
const RAIZ = path.resolve(AQUI, "..", "..");
const REPO = "https://github.com/martinviretti/latido";
const md = fs.readFileSync(path.join(RAIZ, "docs", "resumen_diseno.md"), "utf8").replace(/\r\n/g, "\n");
const commit = execSync("git rev-parse --short HEAD", { cwd: RAIZ }).toString().trim();
// solo se enlaza lo que está en git (config.json, datos/, etc. son locales y en GitHub darían 404)
const enGit = execSync("git ls-files", { cwd: RAIZ }).toString().split(/\r?\n/).filter(Boolean);
const versionado = (r) => enGit.some((f) => f === r || f.startsWith(r + "/"));

// --- índice de símbolos del código: "Clase", "Clase.metodo", "funcion" -> [archivo, línea]
const simbolos = new Map();
const archivos = fs.readdirSync(RAIZ).filter((f) => /\.(py|pyw)$/.test(f));
for (const f of archivos) {
  let clase = null;
  fs.readFileSync(path.join(RAIZ, f), "utf8").split(/\r?\n/).forEach((l, i) => {
    let m = l.match(/^class (\w+)/);
    if (m) { clase = m[1]; agregar(m[1], f, i + 1); return; }
    m = l.match(/^def (\w+)/);
    if (m) { clase = null; agregar(m[1], f, i + 1); return; }
    m = l.match(/^    def (\w+)/);
    if (m && clase) { agregar(`${clase}.${m[1]}`, f, i + 1); agregar(m[1], f, i + 1); }
  });
}
function agregar(nombre, f, linea) {
  if (simbolos.has(nombre)) simbolos.set(nombre, null); // ambiguo: no se enlaza
  else simbolos.set(nombre, [f, linea]);
}
function enlaceCodigo(txt) {
  const limpio = txt.replace(/\(\)$/, "");
  const mod = limpio.match(/^(\w+)\.(\w+)$/); // presencia.Senales, navegador.Receptor
  if (/[./]/.test(limpio) && versionado(limpio.replace(/\/$/, "")))
    return `${REPO}/blob/${commit}/${limpio.replace(/\/$/, "")}`;
  let r = simbolos.get(limpio);
  if (!r && mod && archivos.includes(mod[1] + ".py")) {
    r = simbolos.get(mod[2]);
    if (r && r[0] !== mod[1] + ".py") r = null;
  }
  return r ? `${REPO}/blob/${commit}/${r[0]}#L${r[1]}` : null;
}

// --- diagramas y sus pasos
const diagramas = [];
let fuente = md.replace(/```mermaid\n([\s\S]*?)```\n(?:\s*<!-- pasos\n([\s\S]*?)-->\n)?/g, (_, codigo, pasos) => {
  const lista = (pasos || "").trim().split("\n").filter(Boolean).map((l) => {
    const [ids, ...txt] = l.split("|");
    return { ids: ids.split(",").map((s) => s.trim()).filter(Boolean), txt: txt.join("|").trim() };
  });
  diagramas.push({ codigo: codigo.trim(), pasos: lista });
  return `\n<div data-diagrama="${diagramas.length - 1}"></div>\n`;
});
fuente = fuente.replace(
  /Hay una versión interactiva[^\n]*?\(diseno\.html\)\./,
  "Esta página es la versión para recorrer de [`resumen_diseno.md`](resumen_diseno.md): los diagramas con pasos tienen el botón **Recorrer paso a paso**, y los nombres de código llevan a su línea en GitHub.");

// --- markdown a HTML, con ids en los títulos
const titulos = [];
const slug = (t) => t.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/<[^>]+>/g, "")
  .replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
marked.use({
  renderer: {
    heading({ tokens, depth }) {
      const html = this.parser.parseInline(tokens);
      const id = slug(html);
      if (depth <= 2) titulos.push({ depth, id, txt: html.replace(/<[^>]+>/g, "") });
      return `<h${depth} id="${id}">${html}</h${depth}>\n`;
    },
    codespan({ text }) {
      const crudo = text.replace(/&amp;/g, "&").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&#39;/g, "'");
      const url = enlaceCodigo(crudo);
      return url ? `<a class="cod" href="${url}" target="_blank" rel="noopener" title="Ver en el código"><code>${text}</code></a>`
                 : `<code>${text}</code>`;
    },
    link({ href, tokens }) {
      const txt = this.parser.parseInline(tokens);
      if (/^\.\.\//.test(href)) href = `${REPO}/blob/${commit}/${href.slice(3)}`; // fuera de docs/: a GitHub
      const externo = /^https?:/.test(href);
      return `<a href="${href}"${externo ? ' target="_blank" rel="noopener"' : ""}>${txt}</a>`;
    },
    table(token) {
      return `<div class="tabla">${marked.Renderer.prototype.table.call(this, token)}</div>`;
    },
  },
});
const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
let cuerpo = marked.parse(fuente).replace(/<div data-diagrama="(\d+)"><\/div>/g, (_, n) => {
  const d = diagramas[+n];
  const tipo = d.codigo.split(/\s/)[0];
  const ui = d.pasos.length
    ? `<div class="pasos"><button class="recorrer">▶ Recorrer paso a paso</button>
<span class="nav" hidden><button class="ant" aria-label="Paso anterior">◀ Anterior</button><button class="sig" aria-label="Paso siguiente">Siguiente ▶</button><button class="todo">Ver todo</button></span>
<p class="leyenda" hidden aria-live="polite"></p></div>
<script type="application/json" class="datos-pasos">${JSON.stringify(d.pasos).replace(/</g, "\\u003c")}</script>`
    : "";
  return `<figure class="diag" data-tipo="${tipo}" tabindex="-1"><div class="lienzo"><pre class="mermaid">${esc(d.codigo)}</pre></div>${ui}</figure>`;
});

// --- índice lateral
const toc = titulos.map((t) => `<a class="n${t.depth}" href="#${t.id}">${esc(t.txt)}</a>`).join("\n");

const plantilla = fs.readFileSync(path.join(AQUI, "plantilla.html"), "utf8");
const html = plantilla.replace("{{TOC}}", toc).replace("{{CUERPO}}", cuerpo).replace(/\{\{COMMIT\}\}/g, commit)
  .replace("{{FECHA}}", new Date().toLocaleDateString("es-AR", { day: "numeric", month: "long", year: "numeric" }));
fs.writeFileSync(path.join(RAIZ, "docs", "diseno.html"), html);

// mermaid local, para que la página ande sin internet
const vendor = path.join(RAIZ, "docs", "vendor");
fs.mkdirSync(vendor, { recursive: true });
fs.copyFileSync(path.join(AQUI, "node_modules", "mermaid", "dist", "mermaid.min.js"), path.join(vendor, "mermaid.min.js"));
const conPasos = diagramas.filter((d) => d.pasos.length).length;
console.log(`docs/diseno.html: ${diagramas.length} diagramas (${conPasos} con pasos), ${Math.round(html.length / 1024)} KB, commit ${commit}`);
