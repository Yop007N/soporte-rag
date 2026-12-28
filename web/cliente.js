const $ = s => document.querySelector(s);
const el = (t, x, c) => { const e = document.createElement(t); if (x) e.textContent = x; if (c) e.className = c; return e; };
async function enviar(ruta, datos) {
  const r = await fetch(ruta, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(datos) });
  const d = await r.json();
  if (!r.ok) throw Error(d.error);
  return d;
}
let ultima = "";
for (const q of ["Me mandaron otra cosa, no lo que pedí", "¿Se puede pagar en 6 veces sin recargo?", "¿Venden bicicletas eléctricas?"]) {
  const b = el("button", q, "b"); b.type = "button";
  b.onclick = () => { $("#q").value = q; $("#f").requestSubmit(); };
  $("#ejemplos").append(b);
}
function ofrecerPersona() { $("#persona").hidden = false; $("#fp").hidden = false; $("#estado").textContent = ""; }
function votos(id) {
  const caja = el("div", "", "fila"); caja.append(el("span", "¿Te sirvió?", "s"));
  for (const [texto, sirvio] of [["Sí", true], ["No", false]]) {
    const b = el("button", texto, "b"); b.type = "button";
    b.onclick = async () => {
      caja.replaceChildren(el("span", "Gracias por avisar.", "s"));
      if (!sirvio) ofrecerPersona();
      try { await enviar("/api/voto", { id, sirvio }); } catch { }
    };
    caja.append(b);
  }
  return caja;
}
$("#f").onsubmit = async e => {
  e.preventDefault();
  const r = $("#respuesta"), b = $("#f button"); ultima = $("#q").value;
  b.disabled = true; $("#persona").hidden = true; r.replaceChildren(el("p", "Buscando…"));
  try {
    const d = await enviar("/api/preguntar", { pregunta: ultima });
    r.replaceChildren();
    const n = Object.fromEntries(d.fuentes.map((p, i) => [p.id, i + 1]));
    if (d.estado === "respondida") {
      const p = el("p", "", "grande");
      for (const t of d.partes) { p.append(t.texto); for (const i of new Set(t.citas.map(c => n[c.pasaje]))) p.append(el("sup", `[${i}]`)); }
      r.append(p, votos(d.id));
    } else {
      r.append(el("p", d.estado === "sin_dato" ? "No tengo ese dato. Podés dejarle la consulta a una persona." : "Ahora no puedo redactar una respuesta. Podés leer lo que encontré o dejarle la consulta a una persona.", "grande"));
      ofrecerPersona();
    }
    if (d.fuentes.length) r.append(el("h2", "De dónde sale"));
    d.fuentes.forEach((p, i) => { const a = el("article"); a.append(el("h3", `[${i + 1}] ${p.documento}: ${p.seccion}`), el("p", p.texto)); r.append(a); });
  } catch (err) { r.replaceChildren(el("p", err.message || "No se pudo consultar.", "error")); }
  finally { b.disabled = false; }
};
$("#fp").onsubmit = async e => {
  e.preventDefault(); const b = $("#fp button"); b.disabled = true;
  try { const d = await enviar("/api/persona", { pregunta: ultima, contacto: $("#contacto").value }); $("#estado").textContent = `Listo, tu consulta es la número ${d.numero}.`; $("#fp").hidden = true; }
  catch (err) { $("#estado").textContent = err.message; }
  finally { b.disabled = false; }
};
