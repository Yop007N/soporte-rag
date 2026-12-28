// La misma búsqueda por palabras (BM25) de buscador.py, para que corra en el navegador.
const MINIMO = 3.5;
const VACIAS = new Set("a al algo ante cada como con cual cuando cuanto cuanta cuantos de del desde donde el ella en es esa ese esta este hace hacen hago hasta hay la las le les lo los me mi mis muy no o para pero por puedo pueden que quien quiero se ser si sin sobre son su sus te tengo tiene tienen tu un una uno y ya yo".split(" "));

export function cargar(documentos) {
  const pasajes = [];
  for (const n of Object.keys(documentos).sort()) {
    const crudo = documentos[n], titulo = (crudo.match(/^# (.+)$/m) || [, n])[1].trim();
    for (const bloque of crudo.split(/^## /m).slice(1)) {
      const corte = bloque.indexOf("\n"), seccion = (corte < 0 ? bloque : bloque.slice(0, corte)).trim();
      pasajes.push({ id: `${n}#${seccion}`, documento: titulo, seccion, texto: corte < 0 ? "" : bloque.slice(corte).trim() });
    }
  }
  return pasajes;
}
export const palabras = t => (t.toLowerCase().normalize("NFD").replace(/\p{Mn}/gu, "").match(/[a-z0-9]+/g) || []).filter(p => !VACIAS.has(p)).map(p => p.slice(0, 5));

export function buscar(pasajes, pregunta, k = 3) {
  const docs = pasajes.map(p => { const m = new Map(); for (const w of palabras(`${p.documento}. ${p.seccion}. ${p.texto}`)) m.set(w, (m.get(w) || 0) + 1); return m; });
  const largos = docs.map(d => [...d.values()].reduce((a, b) => a + b, 0)), medio = largos.reduce((a, b) => a + b, 0) / docs.length;
  const k1 = 1.5, b = 0.75, terminos = new Set(palabras(pregunta));
  const puntos = docs.map((d, i) => {
    let s = 0;
    for (const t of terminos) if (d.has(t)) {
      const c = docs.filter(x => x.has(t)).length, f = d.get(t);
      s += Math.log(1 + (docs.length - c + 0.5) / (c + 0.5)) * f * (k1 + 1) / (f + k1 * (1 - b + b * largos[i] / medio));
    }
    return s;
  });
  const mejor = Math.max(0, ...puntos);
  if (mejor < MINIMO) return [];
  return puntos.map((p, i) => [p, i]).filter(([p]) => p >= mejor * 0.6).sort((x, y) => y[0] - x[0]).slice(0, k).map(([p, i]) => ({ ...pasajes[i], puntaje: p }));
}
