import { api } from "../api.js";
import { busy, dialog, field, formError, h, select, toast, uid } from "../dom.js";
import { KINDS, LANGUAGE_LEVELS } from "../format.js";

const NEED = [["required", "Obligatorio"], ["blocking", "Excluyente"], ["desirable", "Deseable"]];
const text = (value, attrs) => h("input", { type: "text", value: value ?? "", ...attrs });
const number = (value, attrs) => h("input", { type: "number", min: 0, inputmode: "decimal", value: value ?? "", ...attrs });
const int = (input) => (input.value === "" ? null : Number(input.value));

function requirementRow(req, lists) {
  const kind = select(Object.entries(KINDS), req.kind, { "aria-label": "Tipo", onchange: () => sync() });
  const name = text(req.name, { "aria-label": "Requisito", required: true, maxlength: 160 });
  const level = select([["", "Sin nivel"], ...LANGUAGE_LEVELS.map((l) => [l, l])], req.level, { "aria-label": "Nivel" });
  const years = number(req.years, { "aria-label": "Años", max: 60, step: 0.5, placeholder: "Años" });
  const need = select(NEED, req.blocking ? "blocking" : req.mandatory ? "required" : "desirable", { "aria-label": "Importancia" });
  const row = h("li", { class: "row" }, req.origin === "ai" ? h("span", { class: "tag" }, "IA") : null, kind, name, level, years, need,
    h("button", { type: "button", onclick: () => row.remove() }, "Quitar"));
  function sync() {
    level.hidden = kind.value !== "language";
    years.hidden = kind.value !== "experience";
    name.setAttribute("list", lists[kind.value]);
  }
  sync();
  row.read = () => ({
    kind: kind.value, name: name.value, level: level.hidden ? "" : level.value, years: years.hidden ? null : int(years),
    mandatory: need.value !== "desirable", blocking: need.value === "blocking",
  });
  return row;
}

export async function jobFormView(ctx, { id }) {
  const v = ctx.vocabulary;
  const withAi = (await api("ai")).settings.provider !== "none";
  const job = id ? await api(`jobs/${id}`) : { requirements: [], source: "", description: "", ...ctx.draft };
  const fromFront = !id && ctx.draft;
  ctx.draft = null;
  const lists = Object.fromEntries(Object.keys(KINDS).map((k) => [k, uid()]));
  const options = { education: [...v.education_levels, ...v.degrees], experience: v.sectors, skill: v.skills, language: ["Inglés", "Español", "Árabe", "Alemán", "Francés"] };
  const optional = (map) => [["", "Sin indicar"], ...Object.entries(map)];
  const places = uid();
  const f = {
    title: text(job.title, { "data-draft": "", required: true, minlength: 2, maxlength: 200 }),
    company: text(job.company, { maxlength: 160 }),
    location: text(job.location, { maxlength: 120, list: places }),
    url: h("input", { type: "url", value: job.url ?? "", maxlength: 2000, placeholder: "https://" }),
    source: text(job.source, { maxlength: 40, placeholder: "InfoJobs, LinkedIn, web de la empresa…" }),
    modality: select(optional(v.modalities), job.modality),
    contract: select(optional(v.contracts), job.contract),
    workday: select(optional(v.workdays), job.workday),
    sector: select([["", "Sin indicar"], ...v.sectors.map((x) => [x, x])], job.sector),
    salary_min: number(job.salary_min, { step: 1 }),
    salary_max: number(job.salary_max, { step: 1 }),
    closes_at: h("input", { type: "date", value: job.closes_at ?? "" }),
    description: h("textarea", { "data-draft": "", rows: 12, maxlength: 30000, value: job.description }),
  };
  const reqs = h("ul", { class: "row-list" }, job.requirements.map((r) => requirementRow(r, lists)));
  const status = h("p", { role: "status" });
  const error = formError();
  const read = h("button", { type: "button" }, "Leer datos del texto");
  const readAi = h("button", { type: "button" }, "Leer también con IA");
  const save = h("button", { class: "primary" }, "Guardar oferta");

  const extract = (button, useAi) => busy(button, async () => {
    if (!f.description.value.trim()) { status.textContent = "Pega antes el texto de la oferta."; f.description.focus(); return; }
    error.clear();
    status.textContent = useAi ? "Leyendo con IA…" : "Leyendo…";
    try {
      const found = await api("jobs/extract", { method: "POST", body: { title: f.title.value, description: f.description.value, use_ai: useAi } });
      let filled = 0;
      for (const key of ["location", "modality", "contract", "workday", "sector", "salary_min", "salary_max"]) {
        if (found[key] != null && found[key] !== "" && !f[key].value) { f[key].value = found[key]; filled++; }
      }
      const known = new Set([...reqs.children].map((r) => { const x = r.read(); return `${x.kind}|${x.name}`; }));
      const fresh = found.requirements.filter((r) => !known.has(`${r.kind}|${r.name}`));
      reqs.append(...fresh.map((r) => requirementRow(r, lists)));
      status.textContent = `Datos rellenados: ${filled}. Requisitos añadidos: ${fresh.length}${useAi ? ` (${fresh.filter((r) => r.origin === "ai").length} propuestos por la IA; ${found.discarded} descartados por no aparecer en el texto)` : ""}. Revísalos antes de guardar: la lectura es automática y puede equivocarse.`;
    } catch (e) { status.textContent = ""; error.show(e); }
  });
  read.addEventListener("click", () => extract(read, false));
  readAi.addEventListener("click", () => extract(readAi, true));
  if (fromFront) extract(read, false);

  const payload = () => ({
    ...Object.fromEntries(["title", "company", "location", "description"].map((k) => [k, f[k].value])),
    ...Object.fromEntries(["modality", "contract", "workday", "sector", "url", "closes_at"].map((k) => [k, f[k].value.trim() || null])),
    source: f.source.value.trim() || "Manual",
    salary_min: int(f.salary_min), salary_max: int(f.salary_max),
    requirements: [...reqs.children].map((r) => r.read()),
  });
  const send = async (force) => {
    const saved = id
      ? await api(`jobs/${id}`, { method: "PUT", body: payload() })
      : await api(`jobs?force=${force}`, { method: "POST", body: payload() });
    toast("Oferta guardada");
    ctx.go(`#/ofertas/${saved.id}`);
  };
  const submit = (e) => {
    e.preventDefault();
    error.clear();
    busy(save, async () => {
      try { await send(false); } catch (err) {
        if (err.status !== 409 || !err.detail.can_force) { error.show(err); return; }
        dialog("¿Es la misma oferta?", [h("p", {}, `${err.message}:`), h("ul", {}, err.detail.jobs.map((j) => h("li", {}, h("a", { href: `#/ofertas/${j.id}` }, `${j.title}, ${j.company || "empresa sin indicar"}`))))], "Guardar de todos modos", () => send(true));
      }
    });
  };
  const datalist = (listId, values) => h("datalist", { id: listId }, values.map((x) => h("option", { value: x })));
  return [
    h("h1", {}, id ? "Editar oferta" : "Añadir oferta"),
    h("form", { class: "form", onsubmit: submit },
      h("section", { class: "panel" }, h("h2", {}, "Texto de la oferta"),
        field("Puesto", f.title), field("Enlace a la oferta", f.url, "Se guarda para abrirla después. JOBRADAR no descarga la página: pega el texto debajo."),
        field("Descripción", f.description), h("div", { class: "actions" }, read, withAi && readAi), status),
      h("section", { class: "panel" }, h("h2", {}, "Datos"), h("div", { class: "cols" },
        field("Empresa", f.company), field("Ubicación", f.location), field("Fuente", f.source), field("Sector", f.sector),
        field("Modalidad", f.modality), field("Contrato", f.contract), field("Jornada", f.workday), field("Cierre de candidaturas", f.closes_at),
        field("Salario mínimo", f.salary_min, "Euros brutos al año"), field("Salario máximo", f.salary_max, "Euros brutos al año"))),
      h("section", { class: "panel" }, h("h2", {}, "Requisitos"),
        h("p", { class: "muted" }, "Un obligatorio que no conste en tu perfil limita la nota a 74; uno excluyente, a 49."), reqs,
        h("button", { type: "button", onclick: () => { const row = requirementRow({ kind: "skill", name: "", mandatory: true }, lists); reqs.append(row); row.querySelector("select").focus(); } }, "Añadir requisito")),
      Object.entries(lists).map(([k, listId]) => datalist(listId, options[k])), datalist(places, v.locations),
      error.node, h("div", { class: "actions" }, save, h("a", { class: "button", href: id ? `#/ofertas/${id}` : "#/ofertas" }, "Cancelar"))),
  ];
}
