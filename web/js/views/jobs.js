import { api } from "../api.js";
import { dial } from "../dial.js";
import { field, h, select } from "../dom.js";
import { date, euros, plural, salary, STAGES, VERDICTS } from "../format.js";

// Enlaces de búsqueda públicos: se abren en tu navegador. JOBRADAR no descarga nada de estos portales.
const PORTALS = {
  LinkedIn: (q, l) => `https://www.linkedin.com/jobs/search/?keywords=${q}&location=${l}`,
  Indeed: (q, l) => `https://es.indeed.com/jobs?q=${q}&l=${l}`,
  InfoJobs: (q) => `https://www.infojobs.net/jobsearch/search-results/list.xhtml?keyword=${q}`,
};

export function facts(job, vocabulary) {
  return [job.location, vocabulary.modalities[job.modality], vocabulary.contracts[job.contract], vocabulary.workdays[job.workday], salary(job)].filter(Boolean);
}

export function verdict(job) {
  const [label, tone] = VERDICTS[job.score_detail.verdict] ?? VERDICTS.sin_datos;
  return h("span", { class: `verdict ${tone}` }, label);
}

const card = (job, vocabulary) => h("li", { class: "card" }, dial(job, 72),
  h("div", {},
    h("h2", {}, h("a", { href: `#/ofertas/${job.id}` }, job.title)),
    h("p", { class: "muted" }, job.company || "Empresa sin indicar"),
    h("p", { class: "score" }, job.score == null ? "Sin nota" : h("span", {}, h("strong", {}, job.score), "/100"), verdict(job)),
    h("ul", { class: "facts" }, facts(job, vocabulary).map((f) => h("li", {}, f))),
    h("p", { class: "muted" }, STAGES[job.stage], job.closes_at && `. Cierra el ${date(job.closes_at)}`)));

function understood(f, vocabulary) {
  return [
    f.text && `Texto: ${f.text}`, f.location && `En ${f.location}`, f.region && "Comunidad de Madrid",
    vocabulary.modalities[f.modality], vocabulary.contracts[f.contract], vocabulary.workdays[f.workday],
    f.salary_min && `Desde ${euros(f.salary_min)}`, f.no_experience && "Sin experiencia obligatoria",
    f.junior && "Hasta 2 años de experiencia",
  ].filter(Boolean);
}

export async function jobsView(ctx, { params }) {
  const state = { q: params.get("q") ?? "", stage: params.get("stage") ?? "", min: params.get("min") ?? "", sort: params.get("sort") ?? "score", page: params.get("page") ?? "1" };
  const link = (change) => {
    const next = new URLSearchParams(Object.entries({ ...state, page: "1", ...change }).filter(([, v]) => v));
    return `#/ofertas?${next}`;
  };
  const query = new URLSearchParams({ q: state.q, stage: state.stage, min_score: state.min || "0", sort: state.sort, page: state.page });
  const data = await api(`jobs?${query}`);
  const chips = understood(data.filters, ctx.vocabulary);
  const terms = encodeURIComponent(data.filters.text || state.q);
  const place = encodeURIComponent(data.filters.location || "Comunidad de Madrid");
  const filtered = state.q || state.stage || state.min;
  const control = (label, key, options) => field(label, select(options, state[key], { onchange: (e) => ctx.go(link({ [key]: e.target.value })) }));
  return [
    h("h1", {}, "Ofertas"),
    chips.length ? h("div", { class: "understood" }, h("span", {}, "Filtros aplicados:"), h("ul", { class: "facts" }, chips.map((c) => h("li", {}, c))), h("a", { href: "#/ofertas" }, "Quitar filtros")) : null,
    h("div", { class: "filters" },
      control("Estado", "stage", [["", "Todos"], ...Object.entries(STAGES)]),
      control("Compatibilidad", "min", [["", "Cualquiera"], ["50", "50 o más"], ["75", "75 o más"], ["90", "90 o más"]]),
      control("Ordenar por", "sort", [["score", "Compatibilidad"], ["recent", "Más recientes"], ["closing", "Fecha de cierre"]])),
    h("p", { role: "status" }, plural(data.total, "oferta guardada", "ofertas guardadas")),
    data.items.length
      ? h("ul", { class: "cards" }, data.items.map((j) => card(j, ctx.vocabulary)))
      : h("section", { class: "empty" }, h("h2", {}, filtered ? "Ninguna oferta guardada coincide" : "Aún no hay ofertas"),
        h("p", {}, filtered ? "Prueba con menos palabras o busca en los portales y pega aquí la oferta que te interese." : "Copia el texto de una oferta y pégalo en «Añadir oferta»."),
        h("a", { class: "button primary", href: "#/ofertas/nueva" }, "Añadir oferta")),
    data.pages > 1 ? h("nav", { class: "actions", "aria-label": "Páginas" },
      data.page > 1 && h("a", { class: "button", href: link({ page: String(data.page - 1) }) }, "Anterior"),
      h("span", {}, `Página ${data.page} de ${data.pages}`),
      data.page < data.pages && h("a", { class: "button", href: link({ page: String(data.page + 1) }) }, "Siguiente")) : null,
    data.filters.text ? h("p", { class: "portals" }, "Buscar lo mismo en: ", Object.entries(PORTALS).map(([name, url]) =>
      h("a", { href: url(terms, place), target: "_blank", rel: "noopener noreferrer" }, `${name} (se abre aparte)`))) : null,
  ].filter(Boolean);
}
