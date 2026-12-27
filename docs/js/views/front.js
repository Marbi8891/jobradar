import { evaluate, extract, V } from "../core.js";
import { h, s } from "../dom.js";
import { CRITERIA, VERDICTS } from "../format.js";

const EXAMPLE = {
  title: "Auxiliar administrativo",
  text: `Empresa de servicios en Getafe selecciona auxiliar administrativo.

Requisitos:
- Grado Medio en Gestión Administrativa
- Imprescindible Excel avanzado
- Al menos 2 años de experiencia en puesto similar
- ContaPlus

Se valorará:
- Inglés B1
- SAP

Se ofrece:
- Contrato indefinido, jornada completa, modelo híbrido
- Salario: 19.000 - 21.000 € brutos/año`,
  have: ["education", "skill|Excel", "experience", "language"],
};
const KIND = { education: "education", experience: "experience", skill: "skills", language: "languages" };
const ORDER = ["education", "experience", "skills", "languages", "location", "modality", "salary"];

const need = (r) => (r.blocking ? "Excluyente" : r.mandatory ? "Obligatorio" : "Deseable");
const label = (r) => (r.kind === "experience" ? (r.years ? `${String(r.years).replace(".", ",")} años de experiencia` : "Experiencia") : `${r.name} ${r.level ?? ""}`.trim());
/** Elemento de perfil que cumple exactamente un requisito marcado. */
const item = (r) => ({ kind: r.kind, name: r.name, level: r.kind === "education" ? (V.LEVELS_EDU[r.name] ? r.name : "") : r.level || (r.kind === "language" ? "Nativo" : ""), years: r.years ?? null, completed: true, detail: "" });

/** Radar que se conserva entre cálculos, para que los sectores crezcan o encojan al marcar requisitos. */
function radar(weights) {
  const C = 100, R = 84;
  const point = (r, a) => [C + r * Math.sin(a), C - r * Math.cos(a)].map((n) => n.toFixed(1));
  let angle = 0;
  const parts = ORDER.map((key) => {
    const a = angle, b = (angle += (weights[key] / 100) * Math.PI * 2), mid = (a + b) / 2;
    const d = `M${C} ${C}L${point(R, a).join(" ")}A${R} ${R} 0 0 1 ${point(R, b).join(" ")}Z`;
    const [x, y] = point(R + 7, mid);
    const side = Math.sin(mid);
    return {
      key, track: s("path", { d, class: "track" }), echo: s("path", { d, class: "echo" }),
      name: s("text", { x, y, dy: "4", "text-anchor": side > 0.25 ? "start" : side < -0.25 ? "end" : "middle" }, CRITERIA[key]),
    };
  });
  const node = s("svg", { viewBox: "-60 0 320 200", class: "dial radar", "aria-hidden": "true" }, parts.map((p) => [p.track, p.echo, p.name]));
  const draw = (criteria) => {
    for (const p of parts) {
      const c = criteria.find((x) => x.key === p.key);
      p.track.classList.toggle("unknown", c.value == null);
      p.name.classList.toggle("off", c.value == null);
      p.echo.style.transform = `scale(${c.value ?? 0})`;
    }
  };
  return { node, draw };
}

function workbench(ctx) {
  let offer = null, text = EXAMPLE.text, title = EXAMPLE.title;
  const chosen = new Set();
  const dial = radar(globalThis.JR.WEIGHTS);
  const paper = h("div", { class: "paper", role: "region", "aria-label": "Texto de la oferta analizada", tabindex: 0 });
  const area = h("textarea", { rows: 14, maxlength: 30000, "aria-label": "Texto de la oferta", placeholder: "Pega aquí el texto completo de una oferta." });
  const list = h("ul", { class: "have" });
  const score = h("p", { class: "result", role: "status" });
  const why = h("p", { class: "muted" });
  const swap = h("button", { type: "button" }, "Probar con otra oferta");
  const read = h("button", { type: "button", class: "primary" }, "Analizar oferta");
  const back = h("button", { type: "button" }, "Volver al ejemplo");
  const heading = h("h2", {});

  function score_() {
    const have = offer.requirements.filter((r) => chosen.has(r));
    const prefs = { weights: {}, locations: offer.location ? [offer.location] : [], modalities: ["remoto", "hibrido", "presencial"], contracts: ["indefinido", "temporal", "practicas"], workdays: ["completa", "parcial"], salary_min: offer.salary_max || offer.salary_min };
    const d = evaluate(offer, have.map(item), prefs);
    dial.draw(d.criteria);
    const [word, tone] = VERDICTS[d.verdict];
    score.replaceChildren(d.score == null ? h("strong", { class: "short" }, "Sin nota") : h("span", {}, h("strong", {}, d.score), "/100"), h("span", { class: `verdict ${tone}` }, word));
    why.textContent = d.cap === 49 ? "Se queda en 49 como máximo: te falta un requisito excluyente."
      : d.cap ? "Se queda en 74 como máximo: te falta un requisito obligatorio."
        : d.score == null ? "La oferta concreta poco. Sin datos suficientes, no se inventa una nota."
          : "Los huecos de cada sector son lo que te falta.";
    // Subraya en la propia oferta qué parte cumples y cuál no.
    const marks = globalThis.JR.spans(text, offer.requirements.map((r) => ({ kind: r.kind, name: r.name, value: chosen.has(r) ? "yes" : "no" })));
    const out = [];
    let at = 0;
    for (const [a, b, state] of marks) { out.push(text.slice(at, a), h("mark", { class: state }, text.slice(a, b))); at = b; }
    paper.replaceChildren(...out, text.slice(at));
  }
  function analyse(initial) {
    offer = extract(title, text);
    chosen.clear();
    for (const r of offer.requirements) if (initial?.some((k) => `${r.kind}|${r.name}`.startsWith(k))) chosen.add(r);
    list.replaceChildren(...offer.requirements.map((r) => h("li", {}, h("label", {},
      h("input", { type: "checkbox", checked: chosen.has(r), onchange: (e) => { if (e.target.checked) chosen.add(r); else chosen.delete(r); score_(); } }),
      h("span", {}, label(r)), h("small", {}, need(r))))));
    if (!offer.requirements.length) list.replaceChildren(h("li", { class: "muted" }, "No se ha reconocido ningún requisito. En la aplicación puedes añadirlos a mano."));
    score_();
  }
  function mode(editing) {
    heading.textContent = editing ? "Pega una oferta" : text === EXAMPLE.text ? "Oferta de ejemplo" : "Tu oferta";
    paper.hidden = editing; area.hidden = !editing; read.hidden = !editing;
    swap.hidden = editing; back.hidden = !editing && text === EXAMPLE.text;
  }
  const reset = () => { text = EXAMPLE.text; title = EXAMPLE.title; area.value = ""; analyse(EXAMPLE.have); mode(false); };
  swap.addEventListener("click", () => { mode(true); area.focus(); });
  back.addEventListener("click", () => { reset(); swap.focus(); });
  read.addEventListener("click", () => {
    if (!area.value.trim()) { area.focus(); return; }
    text = area.value; title = "";
    analyse(); mode(false); list.querySelector("input")?.focus();
  });
  reset();
  return h("div", { class: "bench" },
    h("section", { class: "offer" }, heading, paper, area, h("div", { class: "actions" }, read, swap, back)),
    h("section", { class: "reading" }, h("h2", {}, "Tu encaje"), dial.node, score, why,
      h("fieldset", {}, h("legend", {}, "Marca lo que tienes"), list),
      h("button", { type: "button", class: "primary", onclick: () => { ctx.draft = { title, description: text }; ctx.go("#/ofertas/nueva"); } }, "Guardar y seguir esta oferta")));
}

const RULES = [
  ["Lo obligatorio manda", "Si te falta un requisito obligatorio, la nota no pasa de 74. Si es excluyente, no pasa de 49."],
  ["Lo deseable suma menos", "Un requisito deseable pesa menos de la mitad que uno obligatorio."],
  ["Sin datos no hay nota", "Si la oferta o tu perfil no permiten comparar la mitad de los criterios, JOBRADAR lo dice y no puntúa."],
];
const shot = (name, alt, w, height) => h("img", { src: `img/${name}.webp`, alt, width: w, height, loading: "lazy", decoding: "async" });

export function frontView(ctx) {
  const weights = globalThis.JR.WEIGHTS;
  const open = (cls) => h("a", { class: `button ${cls}`, href: "#/panel" }, "Abrir JOBRADAR");
  return [
    h("header", { class: "f-top" }, h("a", { class: "brand", href: "#/inicio" }, h("img", { src: "icon.svg", alt: "", width: 32, height: 32 }), "JOBRADAR"), open("ghost")),
    h("main", { id: "main", tabindex: "-1", class: "front" },
      h("section", { class: "hero" },
        h("h1", {}, "Comprueba si una oferta encaja contigo antes de enviar el CV"),
        h("p", {}, "Pega una oferta de cualquier portal. JOBRADAR lee los requisitos, los compara con tu perfil y te explica la nota. Gratis y sin registro."),
        workbench(ctx)),
      h("section", { class: "band rules" },
        h("div", {}, h("h2", {}, "Una nota que puedes discutir"), h("p", {}, "Son siete criterios, cada uno con su peso. Puedes cambiarlos en Ajustes. Cada oferta muestra qué cumples, qué no y por qué."),
          h("dl", {}, RULES.map(([t, d]) => h("div", {}, h("dt", {}, t), h("dd", {}, d))))),
        h("ul", { class: "weights", "aria-label": "Peso de cada criterio" }, Object.entries(weights).sort((a, b) => b[1] - a[1]).map(([k, w]) => {
          const fill = h("span", { class: "fill" });
          fill.style.setProperty("--w", `${w * 4}%`);
          return h("li", {}, h("span", {}, CRITERIA[k]), h("b", {}, `${w} %`), fill);
        }))),
      h("section", { class: "band tour" },
        h("div", {}, h("h2", {}, "Sabes en qué punto está cada candidatura"), h("p", {}, "Diez estados, desde «Nueva oferta» hasta «Oferta recibida», con notas, historial y fecha de envío. El panel te avisa de lo que cierra esta semana y de quién lleva 14 días sin contestar.")),
        shot("seguimiento", "Tablero de seguimiento con ofertas de ejemplo repartidas por estado.", 1200, 720),
        h("div", {}, h("h2", {}, "Un CV para cada oferta, sin inventar nada"), h("p", {}, "Ordena tu experiencia real según lo que pide el puesto, avisa si el texto afirma algo que no está en tu perfil y lo descarga en PDF, Word o texto.")),
        shot("documentos", "Editor de CV con un perfil de ejemplo y las palabras clave de la oferta.", 1200, 720)),
      h("section", { class: "band privacy" }, h("h2", {}, "Tus datos se quedan en tu navegador"),
        h("div", { class: "cols" },
          h("p", {}, "No hay cuenta ni servidor que los reciba. Tu perfil, tus ofertas y tus documentos se guardan en este dispositivo."),
          h("p", {}, "Eso también significa que no se sincronizan. Descarga una copia desde Ajustes para guardarla o llevarla a otro equipo."),
          h("p", {}, "JOBRADAR no busca ofertas por ti ni envía candidaturas. Tú decides cuáles guardas y a cuáles te presentas.")),
        open("primary"))),
    h("footer", { class: "f-end" }, h("p", {}, "Un proyecto de Mrabeh Fathi."), h("a", { href: "https://github.com/Marbi8891/jobradar" }, "Ver el código en GitHub")),
  ];
}
