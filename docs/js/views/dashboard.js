import { api } from "../api.js";
import { bars, columns } from "../charts.js";
import { h } from "../dom.js";
import { roleSearches } from "../portals.js";
import { date, plural, STAGES } from "../format.js";

const list = (title, rows, line, empty) => h("section", { class: "panel" }, h("h2", {}, title), rows.length
  ? h("ul", { class: "rows" }, rows.map((r) => h("li", {}, h("a", { href: `#/ofertas/${r.id}` }, r.title), h("span", { class: "muted" }, r.company || "Empresa sin indicar"), h("b", {}, line(r)))))
  : h("p", { class: "muted" }, empty));

export async function dashboardView() {
  const [d, prefs] = await Promise.all([api("dashboard"), api("preferences")]);
  if (!d.total) {
    return [h("h1", {}, "Panel"), h("section", { class: "empty" },
      h("h2", {}, "Añade tu primera oferta"),
      h("p", {}, "Pega el texto de una oferta de cualquier portal. JOBRADAR lee los requisitos, los compara con tu perfil y te explica la nota."),
      h("div", { class: "actions" }, h("a", { class: "button primary", href: "#/ofertas/nueva" }, "Añadir oferta"), h("a", { class: "button", href: "#/perfil" }, "Completar perfil"))), roleSearches(prefs)];
  }
  const n = (...stages) => stages.reduce((sum, k) => sum + (d.stages[k] ?? 0), 0);
  const tile = (label, value, href) => h("li", {}, h("a", { href }, h("strong", {}, value), h("span", {}, label)));
  const sector = (key) => d.by_sector.map((r) => ({ label: r.label, value: r[key] })).filter((r) => r.value != null);
  const filter = (r) => (r.label === "Sin indicar" ? "#/ofertas" : `#/ofertas?q=${encodeURIComponent(r.label)}`);
  return [
    h("h1", {}, "Panel"),
    h("ul", { class: "tiles" },
      tile("Nuevas", n("nueva"), "#/ofertas?stage=nueva"),
      tile("Pendientes de análisis", n("pendiente"), "#/ofertas?stage=pendiente"),
      tile("Compatibles (75 o más)", d.compatible, "#/ofertas?min=75"),
      tile("Enviadas, en espera", n("enviada"), "#/ofertas?stage=enviada"),
      tile("En entrevistas", n("entrevista", "segunda_fase"), "#/seguimiento"),
      tile("Ofertas recibidas", n("oferta"), "#/ofertas?stage=oferta"),
      tile("Rechazadas", n("rechazada"), "#/ofertas?stage=rechazada"),
      tile("Descartadas", n("descartada"), "#/ofertas?stage=descartada")),
    h("div", { class: "grid" },
      list("Mejor encaje sin enviar", d.best, (r) => `${r.score}/100`, "Ninguna oferta llega a «Recomendada». Completa tu perfil o añade más ofertas."),
      list("Cierran en 7 días", d.closing, (r) => date(r.closes_at), "Ninguna oferta cierra esta semana."),
      roleSearches(prefs),
      list("Sin respuesta desde hace 14 días", d.waiting, (r) => `Enviada ${date(r.applied_at)}`, "Nada pendiente de reclamar."),
      columns("Candidaturas enviadas por semana", d.sent_per_week.map((w) => ({ label: date(w.week).replace(/ (de )?\d{4}$/, ""), value: w.count })),
        d.sent ? `Han respondido a ${d.answered} de ${plural(d.sent, "candidatura", "candidaturas")} (${Math.round((d.answered / d.sent) * 100)} %).` : "Aún no has enviado ninguna candidatura."),
      bars("Ofertas por sector", sector("count"), { href: filter }),
      bars("Ofertas por ubicación", d.by_location.map((r) => ({ label: r.label, value: r.count })), { href: (r) => (r.label === "Sin indicar" ? "#/ofertas" : `#/ofertas?q=${encodeURIComponent(`en ${r.label}`)}`) }),
      bars(`Compatibilidad media por sector${d.average_score == null ? "" : ` (total: ${d.average_score})`}`, sector("score"), { href: filter, max: 100, empty: "Todavía no hay ofertas puntuadas." }),
      bars("Ofertas por estado", Object.entries(STAGES).map(([k, label]) => ({ key: k, label, value: n(k) })).filter((r) => r.value), { href: (r) => `#/ofertas?stage=${r.key}` })),
  ];
}
