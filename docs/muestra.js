import { cargar, buscar } from "./buscador.js";
const $ = s => document.querySelector(s);
const el = (t, x, c) => { const e = document.createElement(t); if (x) e.textContent = x; if (c) e.className = c; return e; };
const { documentos, guardadas } = await (await fetch("datos.json")).json();
const normal = t => t.toLowerCase().normalize("NFD").replace(/\p{Mn}/gu, "").replace(/[^a-z0-9]+/g, " ").trim();
const deClaude = new Map(Object.entries(guardadas).map(([p, r]) => [normal(p), r]));
let pasajes = cargar(documentos), editado = false, ultima = "";
const pedidos = [], faltan = new Map();

for (const q of ["¿Se puede pagar en 6 veces sin recargo?", "Me quedó chica la campera, ¿me cobran por cambiarla?", "Lavé la mochila en el lavarropas y se rompió, ¿me la cubren?", "¿Venden bicicletas eléctricas?"]) {
  const b = el("button", q, "b"); b.type = "button";
  b.onclick = () => { $("#q").value = q; $("#f").requestSubmit(); };
  $("#ejemplos").append(b);
}
function fuentes(lista) {
  return lista.map((p, i) => { const a = el("article"); a.append(el("h3", `[${i + 1}] ${p.documento}: ${p.seccion}`), el("p", p.texto)); return a; });
}
$("#f").onsubmit = e => {
  e.preventDefault(); ultima = $("#q").value.trim(); if (!ultima) return;
  const r = $("#respuesta"); r.replaceChildren(); $("#persona").hidden = true;
  // Si cambió algún documento, una respuesta guardada puede haber quedado vieja.
  const g = editado ? null : deClaude.get(normal(ultima));
  const halladas = g ? pasajes.filter(p => g.pasajes.includes(p.id)) : buscar(pasajes, ultima);
  if (g && g.estado === "respondida") {
    r.append(el("p", g.respuesta, "grande"), el("p", "Respuesta de Claude guardada en la prueba.", "s"), el("h2", "De dónde sale"), ...fuentes(halladas));
  } else if (!g && halladas.length) {
    r.append(el("p", "Esto es lo más parecido que hay en los documentos.", "grande"), el("p", "En la versión completa, Claude lee estos pasajes y redacta la respuesta.", "s"), ...fuentes(halladas));
    $("#persona").hidden = false;
  } else {
    r.append(el("p", "No tengo ese dato. Podés dejarle la consulta a una persona.", "grande"));
    faltan.set(ultima, (faltan.get(ultima) || 0) + 1); $("#persona").hidden = false;
  }
  $("#derivar").hidden = false; $("#estado").textContent = "";
};
$("#derivar").onclick = () => { pedidos.push(ultima); $("#derivar").hidden = true; $("#estado").textContent = `Listo, es la consulta número ${pedidos.length}. Mirala en el Panel.`; };

const vacio = t => [el("p", t, "s")];
function pintarPanel() {
  $("#pedidos").replaceChildren(...(pedidos.length ? pedidos.map((p, i) => { const a = el("article"); a.append(el("h3", `N.º ${i + 1}: ${p}`)); return a; }) : vacio("Nadie está esperando.")));
  $("#mejorar").replaceChildren(...(faltan.size ? [...faltan].map(([p, n]) => { const a = el("article"); a.append(el("p", p), el("p", n === 1 ? "1 vez" : n + " veces", "s")); return a; }) : vacio("Nada por ahora.")));
}
function mostrar(panel) {
  $("#panel").hidden = !panel; $("#cliente").hidden = panel;
  $("#ver-panel").className = panel ? "" : "b"; $("#ver-cliente").className = panel ? "b" : "";
  $("#ver-panel").setAttribute("aria-pressed", panel); $("#ver-cliente").setAttribute("aria-pressed", !panel);
  if (panel) pintarPanel();
}
$("#ver-panel").onclick = () => mostrar(true);
$("#ver-cliente").onclick = () => mostrar(false);
const elegir = () => { $("#texto").value = documentos[$("#cual").value]; $("#guardado").textContent = ""; };
$("#cual").append(...Object.keys(documentos).map(n => new Option(n, n)));
$("#cual").onchange = elegir; elegir();
$("#editar").onsubmit = e => {
  e.preventDefault(); const n = $("#cual").value, prueba = { ...documentos, [n]: $("#texto").value };
  if (!cargar({ [n]: prueba[n] }).length) { $("#guardado").textContent = "Hace falta al menos una sección que empiece con ##."; return; }
  documentos[n] = prueba[n]; pasajes = cargar(documentos); editado = true; faltan.clear(); pintarPanel();
  $("#guardado").textContent = "Guardado. Volvé a Cliente y probá la pregunta.";
};
