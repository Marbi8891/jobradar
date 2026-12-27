import { h } from "./dom.js";

/** Barras horizontales con el valor escrito. Con `href`, cada fila abre las ofertas que representa. */
export function bars(title, rows, { href, max, suffix = "", empty }) {
  if (!rows.length) return h("section", { class: "panel" }, h("h2", {}, title), h("p", { class: "muted" }, empty));
  const highest = max ?? Math.max(...rows.map((r) => r.value));
  return h("section", { class: "panel" }, h("h2", {}, title), h("ul", { class: "bars" }, rows.map((r) => {
    const fill = h("span", { class: "fill" });
    fill.style.setProperty("--w", `${(r.value / highest) * 100}%`);
    const body = [h("span", { class: "name" }, r.label), h("span", { class: "track" }, fill), h("b", {}, `${r.value}${suffix}`)];
    return h("li", {}, href ? h("a", { href: href(r) }, body) : h("div", {}, body));
  })));
}

export function columns(title, rows, note) {
  const highest = Math.max(1, ...rows.map((r) => r.value));
  return h("section", { class: "panel" }, h("h2", {}, title), h("ol", { class: "columns" }, rows.map((r) => {
    const fill = h("span", { class: "fill" });
    fill.style.setProperty("--h", `${(r.value / highest) * 100}%`);
    return h("li", { title: `Semana del ${r.label}: ${r.value}` },
      h("b", {}, r.value || ""), h("span", { class: "track" }, fill), h("span", { class: "name" }, r.label));
  })), h("p", { class: "muted" }, note));
}
