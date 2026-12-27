import { api } from "../api.js";
import { busy, field, formError, h, select, toast } from "../dom.js";
import { LANGUAGE_LEVELS, plural } from "../format.js";

const SECTIONS = {
  experience: ["Experiencia", "Indica los años de cada una: sin ellos no se puede comprobar la experiencia que piden."],
  education: ["Formación", "Lo que esté en curso cuenta la mitad."],
  skill: ["Competencias", "Solo lo que puedas demostrar en una entrevista."],
  language: ["Idiomas", ""],
};

function row(item, v) {
  const name = h("input", { type: "text", value: item.name, required: true, maxlength: 160, "aria-label": "Nombre" });
  const level = item.kind === "language" ? select([["", "Sin nivel"], ...LANGUAGE_LEVELS.map((l) => [l, l])], item.level, { "aria-label": "Nivel" })
    : item.kind === "education" ? select([["", "Curso, sin nivel oficial"], ...v.education_levels.map((l) => [l, l])], item.level, { "aria-label": "Nivel" })
      : item.kind === "skill" ? h("input", { type: "text", value: item.level, maxlength: 40, placeholder: "Nivel", "aria-label": "Nivel" }) : null;
  const years = item.kind === "experience" ? h("input", { type: "number", min: 0, max: 60, step: 0.1, value: item.years ?? "", placeholder: "Años", "aria-label": "Años" }) : null;
  const done = item.kind === "education" ? select([["yes", "Terminada"], ["no", "En curso"]], item.completed ? "yes" : "no", { "aria-label": "Situación" }) : null;
  const long = ["experience", "education"].includes(item.kind);
  const detail = long ? h("textarea", { rows: 2, maxlength: 2000, value: item.detail, "aria-label": "Detalle para el CV", placeholder: item.kind === "experience" ? "Empresa, fechas y funciones, una por línea. Sale en el CV" : "Centro y fechas. Sale en el CV" }) : null;
  const node = h("li", { class: "row" }, name, level, years, done, h("button", { type: "button", onclick: () => node.remove() }, "Quitar"), detail);
  node.read = () => ({ ...item, name: name.value, level: level?.value ?? "", years: years && years.value !== "" ? Number(years.value) : null, completed: done?.value !== "no", detail: detail?.value ?? item.detail });
  return node;
}

export async function profileView(ctx) {
  const p = await api("profile");
  const input = (key, attrs) => h("input", { type: "text", value: p[key], ...attrs });
  const f = {
    full_name: input("full_name", { maxlength: 160, autocomplete: "name" }), headline: input("headline", { maxlength: 200 }),
    city: input("city", { maxlength: 120 }), contact: input("contact", { maxlength: 300 }), summary: h("textarea", { rows: 4, maxlength: 4000, value: p.summary }),
  };
  const lists = {};
  const error = formError();
  const save = h("button", { class: "primary" }, "Guardar perfil");
  const sections = Object.entries(SECTIONS).map(([kind, [title, hint]]) => {
    const list = lists[kind] = h("ul", { class: "row-list" }, p.items.filter((i) => i.kind === kind).map((i) => row(i, ctx.vocabulary)));
    const add = () => { const n = row({ kind, name: "", level: "", years: null, completed: true, detail: "" }, ctx.vocabulary); list.append(n); n.querySelector("input").focus(); };
    return h("section", { class: "panel" }, h("h2", {}, title), hint && h("p", { class: "muted" }, hint), list, h("button", { type: "button", onclick: add }, `Añadir a ${title.toLowerCase()}`));
  });
  const submit = (e) => {
    e.preventDefault();
    error.clear();
    busy(save, async () => {
      try {
        const body = { ...Object.fromEntries(Object.entries(f).map(([k, n]) => [k, n.value])), items: Object.values(lists).flatMap((l) => [...l.children].map((r) => r.read())) };
        const { rescored } = await api("profile", { method: "PUT", body });
        toast(`Perfil guardado. ${plural(rescored, "oferta recalculada", "ofertas recalculadas")}.`);
      } catch (err) { error.show(err); }
    });
  };
  return [h("h1", {}, "Perfil"), h("form", { class: "form", onsubmit: submit },
    h("section", { class: "panel" }, h("h2", {}, "Datos personales"), h("div", { class: "cols" }, field("Nombre completo", f.full_name), field("Titular", f.headline), field("Municipio", f.city), field("Contacto para el CV", f.contact, "Teléfono, correo y LinkedIn. Nunca se envía a la IA.")), field("Resumen", f.summary)),
    sections, error.node, h("div", { class: "actions sticky" }, save))];
}
