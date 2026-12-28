import { cargar, buscar } from "./buscador.js";
const $ = s => document.querySelector(s);
const el = (t, x, c) => { const e = document.createElement(t); if (x) e.textContent = x; if (c) e.className = c; return e; };
const boton = (x, c, f) => { const b = el("button", x, c); b.type = "button"; b.onclick = f; return b; };
const { documentos, guardadas } = await (await fetch("datos.json")).json();
const normal = t => t.toLowerCase().normalize("NFD").replace(/\p{Mn}/gu, "").replace(/[^a-z0-9]+/g, " ").trim();
const deClaude = new Map(Object.entries(guardadas).map(([p, r]) => [normal(p), r]));
let pasajes = cargar(documentos);
const deFabrica = new Map(pasajes.map(p => [p.id, p.texto]));
let pedidos = [{ n: 1, pregunta: "¿Hacen envíos a Brasil?", ejemplo: true }], numero = 1;
const faltan = new Map([["¿Alquilan carpas por fin de semana?", { veces: 2, ejemplo: true }]]);

// Aviso breve, con opción de deshacer
let reloj;
function avisar(texto, accion, hacer) {
  clearTimeout(reloj); const a = $("#aviso"); a.replaceChildren(el("span", texto));
  if (accion) a.append(boton(accion, "", () => { a.replaceChildren(); hacer(); }));
  reloj = setTimeout(() => a.replaceChildren(), accion ? 10000 : 5000);
}

// Ayuda al cliente
for (const q of ["¿Se puede pagar en 6 veces sin recargo?", "Me quedó chica la campera, ¿me cobran por cambiarla?", "¿Cuánta garantía tiene una mochila?", "¿Venden bicicletas eléctricas?"]) {
  const li = el("li"); li.append(boton(q, "", () => preguntar(q))); $("#ejemplos").append(li);
}
function pintarTemas() {
  $("#temas").replaceChildren(...Object.keys(documentos).map(n => {
    const suyos = pasajes.filter(p => p.id.startsWith(n + "#")), d = el("details"), c = el("div");
    d.append(el("summary", suyos[0].documento), c);
    for (const p of suyos) c.append(el("h3", p.seccion), el("p", p.texto));
    return d;
  }));
}
function resolver(q) {
  const halladas = buscar(pasajes, q), g = deClaude.get(normal(q));
  // Una respuesta guardada vale mientras nada de lo que toca haya cambiado en los documentos.
  const cambio = p => deFabrica.get(p.id) !== p.texto;
  const citados = g ? pasajes.filter(p => g.pasajes.includes(p.id)) : [];
  if (g && citados.length === g.pasajes.length && ![...citados, ...halladas].some(cambio))
    return g.estado === "respondida" ? { tipo: "claude", texto: g.respuesta, fuentes: citados } : { tipo: "nada", fuentes: [] };
  return { tipo: halladas.length ? "parecido" : "nada", fuentes: halladas };
}
const falta = (q, motivo) => { const f = faltan.get(q) || { veces: 0 }; faltan.set(q, { veces: f.veces + 1, motivo }); contar(); };
function ofrecerPersona(q, texto) {
  const c = el("div", "", "persona"), b = boton("Pasar a una persona", "", () => {
    pedidos.push({ n: ++numero, pregunta: q }); contar();
    c.replaceChildren(el("p", `Listo, es la consulta número ${numero}. En esta muestra la ves en el panel del equipo.`), boton("Ver en el panel", "b", () => mostrar(true)));
    c.querySelector("button").focus();
  });
  c.append(el("p", texto), b); return c;
}
function preguntar(q) {
  q = q.trim(); $("#q").value = q;
  $("#falta").textContent = q ? "" : "Escribí tu consulta para poder buscar.";
  if (!q) { $("#q").focus(); return; }
  const r = $("#respuesta"), { tipo, texto, fuentes } = resolver(q);
  r.replaceChildren(el("p", q, "pregunta"));
  if (tipo === "claude") r.append(el("p", texto, "grande"), el("span", "Respuesta de Claude, guardada en la prueba", "origen"));
  if (tipo === "parecido") r.append(el("p", fuentes.length > 1 ? "Encontré esto en los documentos" : "Esto dicen los documentos", "grande"), el("span", "En la versión completa, Claude lo lee y redacta la respuesta", "origen"));
  if (tipo === "nada") {
    r.append(el("p", "No tengo ese dato.", "grande"), ofrecerPersona(q, "Prefiero no inventar. Le puedo pasar tu consulta a una persona del equipo."));
    falta(q);
  } else {
    if (tipo === "claude") r.append(el("h3", "De dónde sale"));
    for (const p of fuentes) { const a = el("article", "", "fuente"); a.append(el("h3", p.seccion), el("p", p.texto), el("small", p.documento)); r.append(a); }
    const v = el("div", "", "acciones");
    v.append(el("span", "¿Te sirvió?"),
      boton("Sí", "b", () => { v.replaceChildren(el("span", "Gracias por avisar.")); }),
      boton("No", "b", () => { falta(q, "no sirvió"); const c = ofrecerPersona(q, "Gracias por avisar. Lo puede ver una persona del equipo."); v.replaceWith(c); c.querySelector("button").focus(); }));
    r.append(v);
  }
  r.hidden = false; $("#cliente").classList.add("con-respuesta"); scrollTo(0, 0); r.focus({ preventScroll: true });
}
$("#f").onsubmit = e => { e.preventDefault(); preguntar($("#q").value); };
$("#q").oninput = () => { $("#falta").textContent = ""; };

// Panel del equipo
function contar() { const n = pedidos.length; $("#cuenta").textContent = n || ""; $("#cuenta").setAttribute("aria-label", n + " esperando"); }
const fila = (texto, nota, ...bs) => { const li = el("li"), d = el("div"); d.append(el("p", texto)); if (nota) d.append(el("p", nota, "s")); li.append(d, ...bs); return li; };
function pintarListas() {
  $("#pedidos").replaceChildren(...(pedidos.length ? pedidos.map(p => fila(p.pregunta, `N.º ${p.n}${p.ejemplo ? ", de ejemplo" : ""}`, boton("Marcar resuelta", "b", () => {
    const antes = pedidos; pedidos = pedidos.filter(x => x !== p); pintarListas();
    avisar(`Consulta ${p.n} resuelta`, "Deshacer", () => { pedidos = antes; pintarListas(); });
  }))) : [fila("Nadie está esperando.")]));
  $("#mejorar").replaceChildren(...(faltan.size ? [...faltan].map(([q, f]) => fila(q, `${f.veces === 1 ? "1 vez" : f.veces + " veces"}${f.motivo ? ", " + f.motivo : ""}${f.ejemplo ? ", de ejemplo" : ""}`, boton("Agregar respuesta", "b", () => agregarPara(q)))) : [fila("No falta nada por ahora.")]));
  contar();
}
const leer = n => cargar({ [n]: documentos[n] }).map(p => ({ seccion: p.seccion, texto: p.texto }));
const nombreDe = n => (documentos[n].match(/^# (.+)$/m) || [, n])[1].trim();
const borradores = {}; let actual = Object.keys(documentos)[0], paraProbar = "";
const secciones = () => borradores[actual] ||= leer(actual);
const distinto = n => !!borradores[n] && JSON.stringify(borradores[n]) !== JSON.stringify(leer(n));
function pintarDocs() {
  $("#docs").replaceChildren(...Object.keys(documentos).map(n => {
    const b = boton(nombreDe(n), "", () => { actual = n; pintarEditor(); [...$("#docs").children].find(x => x.getAttribute("aria-pressed") === "true").focus(); });
    b.setAttribute("aria-pressed", n === actual); if (distinto(n)) b.append(el("small", "sin guardar")); return b;
  }));
  $("#guardar").hidden = !distinto(actual);
}
function pintarEditor() {
  $("#titulo-doc").textContent = nombreDe(actual);
  $("#secciones").replaceChildren(...secciones().map((s, i) => {
    const c = el("div", "", "seccion"), lt = el("label", "Título"), lx = el("label", "Texto"), t = el("input"), x = el("textarea"), pie = el("div", "", "pie"), err = el("p", "", "error");
    t.id = `t${i}`; x.id = `x${i}`; err.id = `e${i}`; lt.htmlFor = t.id; lx.htmlFor = x.id; t.value = s.seccion; x.value = s.texto; x.rows = 3; t.maxLength = 120; x.spellcheck = t.spellcheck = true;
    for (const campo of [t, x]) { campo.setAttribute("aria-describedby", err.id); campo.oninput = () => { s[campo === t ? "seccion" : "texto"] = campo.value; campo.removeAttribute("aria-invalid"); err.textContent = ""; pintarDocs(); }; }
    const q = boton("Quitar", "b quitar", () => {
      const lista = secciones(), n = actual; lista.splice(i, 1); pintarEditor(); $("#titulo-doc").focus({ preventScroll: true });
      avisar("Sección quitada", "Deshacer", () => { (borradores[n] ||= leer(n)).splice(i, 0, s); actual = n; pintarEditor(); });
    });
    q.setAttribute("aria-label", `Quitar la sección ${s.seccion || "nueva"}`);
    pie.append(err, q); c.append(lt, t, lx, x, pie); return c;
  }));
  pintarDocs();
}
function nueva(titulo) {
  secciones().push({ seccion: titulo, texto: "" }); pintarEditor();
  const i = secciones().length - 1, campo = $(titulo ? `#x${i}` : `#t${i}`);
  campo.closest(".seccion").scrollIntoView({ block: "center" }); campo.focus({ preventScroll: true });
}
$("#agregar").onclick = () => nueva("");
function agregarPara(q) {
  // Propone el tema más cercano; se puede elegir otro.
  const cerca = buscar(pasajes, q)[0]; actual = cerca ? cerca.id.split("#")[0] : "soporte-y-cuenta"; paraProbar = q;
  if (secciones().some(s => s.seccion === q)) { pintarEditor(); $(`#x${secciones().findIndex(s => s.seccion === q)}`).focus(); } else nueva(q);
}
$("#descartar").onclick = () => {
  const n = actual, antes = borradores[n]; delete borradores[n]; pintarEditor(); $("#titulo-doc").focus({ preventScroll: true });
  avisar("Cambios descartados", "Deshacer", () => { borradores[n] = antes; actual = n; pintarEditor(); });
};
$("#editar").onsubmit = e => {
  e.preventDefault(); if (!distinto(actual)) return;
  // Un renglón que empieza con # se leería como título, así que se limpia.
  const lista = secciones().map(s => ({ seccion: s.seccion.trim().replace(/^#+\s*/, ""), texto: s.texto.trim().replace(/^#+\s*/gm, "") }));
  if (!lista.length) { avisar("El tema necesita al menos una sección."); return; }
  let primero;
  lista.forEach((s, i) => {
    const repetido = lista.findIndex(o => o.seccion === s.seccion) < i;
    const mal = !s.seccion ? ["t", "Falta el título."] : repetido ? ["t", "Ya hay otra sección con este título."] : !s.texto ? ["x", "Falta el texto."] : null;
    $(`#e${i}`).textContent = mal ? mal[1] : ""; if (!mal) return;
    const c = $(`#${mal[0]}${i}`); c.setAttribute("aria-invalid", "true"); primero ||= c;
  });
  if (primero) { primero.focus(); return; }
  documentos[actual] = `# ${nombreDe(actual)}\n\n` + lista.map(s => `## ${s.seccion}\n${s.texto}\n`).join("\n");
  delete borradores[actual]; pasajes = cargar(documentos);
  for (const [q, f] of faltan) if (f.motivo ? q === paraProbar : resolver(q).tipo !== "nada") faltan.delete(q);
  pintarListas(); pintarEditor(); pintarTemas(); $("#titulo-doc").focus({ preventScroll: true });
  const q = paraProbar; paraProbar = "";
  if (q) avisar("Guardado", "Probar la pregunta", () => { mostrar(false); preguntar(q); }); else avisar("Guardado. Ya se usa en las respuestas.");
};
function mostrar(panel) {
  $("#panel").hidden = !panel; $("#cliente").hidden = panel;
  for (const [b, si] of [[$("#ver-panel"), panel], [$("#ver-cliente"), !panel]]) si ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current");
  if (panel) { pintarListas(); pintarDocs(); } scrollTo(0, 0); $("#contenido").focus({ preventScroll: true });
}
$("#ver-panel").onclick = () => mostrar(true);
$("#ver-cliente").onclick = () => mostrar(false);
pintarTemas(); pintarEditor(); pintarListas();
