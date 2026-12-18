"""Arma docs/recorrido.html: la plantilla + las capturas de capturas_tour.py, todo en un solo archivo."""
import base64, json, struct
from pathlib import Path
AQUI = Path(__file__).parent
s = (AQUI / "tour_plantilla.html").read_text("utf-8")
s = s.replace('document.addEventListener("click", (e) => { if (e.target.id === "sig" && PASOS[actual].portada) ir(1); }, true);\n', "")
s = s.replace('${quedan ? "" : ""}', "")
img, tam = {}, {}
for p in sorted((AQUI / "capturas").glob("*.png")):
    b = p.read_bytes()
    w, h = struct.unpack(">II", b[16:24])
    img[p.stem] = "data:image/png;base64," + base64.b64encode(b).decode()
    tam[p.stem] = [w, h]
s = s.replace("/*IMAGENES*/{}", json.dumps(img)).replace("/*TAMANOS*/{}", json.dumps(tam))
out = AQUI.parents[1] / "docs" / "recorrido.html"
out.parent.mkdir(exist_ok=True)
out.write_text(s, "utf-8")
print(out, round(len(s) / 1024), "KB", tam.get("panel_enfoque"))
