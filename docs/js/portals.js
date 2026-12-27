import { h } from "./dom.js";

// Enlaces de búsqueda públicos: se abren en tu navegador. JOBRADAR no descarga nada de estos portales.
const PORTALS = {
  LinkedIn: (q, l) => `https://www.linkedin.com/jobs/search/?keywords=${q}&location=${l}`,
  Indeed: (q, l) => `https://es.indeed.com/jobs?q=${q}&l=${l}`,
  InfoJobs: (q) => `https://www.infojobs.net/jobsearch/search-results/list.xhtml?keyword=${q}`,
};
export const searches = (terms, place) => Object.entries(PORTALS).map(([name, url]) =>
  h("a", { href: url(encodeURIComponent(terms), encodeURIComponent(place)), target: "_blank", rel: "noopener noreferrer", "aria-label": `${terms} en ${name} (se abre aparte)` }, name));

/** Los puestos que el usuario ha indicado en Ajustes, con la búsqueda preparada. */
export const roleSearches = ({ roles, locations }) => h("section", { class: "panel" }, h("h2", {}, "Tus búsquedas"), roles.length
  ? [h("ul", { class: "searches" }, roles.map((r) => h("li", {}, h("b", {}, r), h("span", { class: "portals" }, searches(r, locations[0] ?? "Madrid"))))),
    h("p", { class: "muted" }, `Buscan en ${locations[0] ?? "Madrid"}, tu primera zona; InfoJobs, en toda España. Cuando una oferta te interese, pégala en «Añadir oferta».`)]
  : h("p", { class: "muted" }, "Indica en ", h("a", { href: "#/ajustes" }, "Ajustes"), " qué puestos buscas y aquí tendrás la búsqueda hecha en cada portal."));
