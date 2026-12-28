const $ = s => document.querySelector(s);
const el = (t, x, c) => { const e = document.createElement(t); if (x) e.textContent = x; if (c) e.className = c; return e; };
let clave = "", docs = {}; // la clave vive solo en esta pestaña, no se guarda
async function api(ruta, datos) {
  const r = await fetch(ruta, { method: datos ? "POST" : "GET", headers: { Authorization: "Bearer " + clave, "Content-Type": "application/json" }, body: datos && JSON.stringify(datos) });
  const d = await r.json(); if (!r.ok) throw Error(d.error); return d;
}
function barra(nombre, usado, tope) {
  const a = el("article"), p = el("progress"); p.max = tope; p.value = Math.min(usado, tope); p.setAttribute("aria-label", nombre);
  a.append(el("p", `${nombre}: ${usado.toFixed(4)} de ${tope.toFixed(2)} USD`), p); return a;
}
function elegir(n) { $("#cual").value = n; $("#texto").value = docs[n]; $("#guardado").textContent = ""; }
async function cargar(elegido) {
  const d = await api("/api/panel"), g = d.gasto; docs = d.documentos;
  $("#modelo").textContent = "Modelo " + d.modelo + ". Al llegar al tope, el asistente deja de llamar a Claude y deriva a una persona.";
  $("#gasto").replaceChildren(barra("Hoy", g.dia, g.tope_dia), barra("Este mes", g.mes, g.tope_mes));
  $("#pedidos").replaceChildren(...(d.pedidos.length ? d.pedidos.map(p => {
    const a = el("article"), b = el("button", "Resuelto", "b"); b.type = "button";
    b.onclick = async () => { try { await api("/api/resolver", { id: p.id }); a.remove(); } catch (e) { $("#error").textContent = e.message; } };
    a.append(el("h3", `N.º ${p.id}: ${p.pregunta}`), el("p", `${p.contacto} · ${new Date(p.cuando * 1000).toLocaleString("es")}`, "s"), b); return a;
  }) : [el("p", "Nadie está esperando.", "s")]));
  $("#mejorar").replaceChildren(...(d.a_mejorar.length ? d.a_mejorar.map(m => {
    const a = el("article"); a.append(el("p", m.pregunta), el("p", m.veces === 1 ? "1 vez" : m.veces + " veces", "s")); return a;
  }) : [el("p", "Nada por ahora.", "s")]));
  $("#cual").replaceChildren(...Object.keys(docs).map(n => new Option(n, n)));
  elegir(elegido || Object.keys(docs)[0]);
}
$("#entrar").onsubmit = async e => {
  e.preventDefault(); clave = $("#clave").value; $("#error").textContent = "";
  try { await cargar(); $("#panel").hidden = false; $("#entrar").hidden = true; $("#clave").value = ""; } catch (err) { $("#error").textContent = err.message; }
};
$("#cual").onchange = e => elegir(e.target.value);
$("#nuevo").onclick = () => {
  const n = (prompt("Nombre corto, por ejemplo: horarios") || "").trim(); if (!n) return;
  if (!(n in docs)) { docs[n] = `# ${n}\n\n## Primera sección\nEscribí acá el dato.\n`; $("#cual").append(new Option(n, n)); } elegir(n);
};
$("#editar").onsubmit = async e => {
  e.preventDefault(); const n = $("#cual").value, b = $("#editar button"); b.disabled = true;
  try { await api("/api/documento", { nombre: n, texto: $("#texto").value }); await cargar(n); $("#guardado").textContent = "Guardado. Ya se usa en las respuestas."; }
  catch (err) { $("#guardado").textContent = err.message; } finally { b.disabled = false; }
};
