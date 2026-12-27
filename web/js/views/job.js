import { api } from "../api.js";
import { dial } from "../dial.js";
import { busy, dialog, field, h, select, toast } from "../dom.js";
import { CRITERIA, date, dateTime, STAGES } from "../format.js";
import { facts, verdict } from "./jobs.js";

const need = (c) => (c.blocking ? "Excluyente" : c.mandatory ? "Obligatorio" : "Deseable");
const state = (v) => (v == null ? ["Sin comprobar", "none"] : v >= 1 ? ["Cumples", "good"] : v > 0 ? ["En parte", "warn"] : ["No consta", "bad"]);

function criterion(c) {
  const percent = c.value == null ? "Sin datos" : `${Math.round(c.value * 100)} %`;
  return h("li", {},
    h("div", { class: "criterion" }, h("h3", {}, CRITERIA[c.key]), h("b", {}, percent), h("span", { class: "muted" }, `Peso ${c.weight}`)),
    c.reason && h("p", { class: "muted" }, c.reason),
    c.checks.length ? h("ul", { class: "checks-list" }, c.checks.map((k) => {
      const [label, tone] = state(k.value);
      return h("li", {}, h("span", { class: `verdict ${tone}` }, label), h("span", {}, h("b", {}, k.name), ` (${need(k).toLowerCase()}). ${k.reason}`));
    })) : null);
}

function explanation(d) {
  const lines = [];
  if (d.cap) lines.push(d.cap === 49 ? "La nota se limita a 49 porque no cumples del todo un requisito excluyente." : "La nota se limita a 74 porque no consta un requisito obligatorio.");
  if (d.coverage < 50) lines.push(`Sin nota: solo se ha podido comparar el ${d.coverage} % de los criterios. Añade requisitos a la oferta o datos a tu perfil.`);
  else if (d.coverage < 100) lines.push(`Calculada con el ${d.coverage} % de los criterios; el resto no tiene datos y no cuenta.`);
  return [...lines, ...d.warnings];
}

export async function jobView(ctx, { id }) {
  const job = await api(`jobs/${id}`);
  const d = job.score_detail;
  const stage = select(Object.entries(STAGES), job.stage);
  const applied = h("input", { type: "date", value: job.applied_at ?? "" });
  const move = h("button", {}, "Guardar estado");
  const note = h("textarea", { rows: 3, maxlength: 4000, required: true });
  const addNote = h("button", {}, "Añadir nota");
  const run = (button, action, message) => busy(button, async () => {
    try { await action(); toast(message); await ctx.refresh(); } catch (e) { toast(e.message); }
  });
  const remove = () => dialog("Eliminar oferta", h("p", {}, `Se borrará «${job.title}» con sus notas e historial. No se puede deshacer. Si solo quieres apartarla, cámbiala a «Descartada».`), "Eliminar oferta", async () => {
    await api(`jobs/${id}`, { method: "DELETE" });
    toast("Oferta eliminada");
    ctx.go("#/ofertas");
  }, { danger: true });
  return [
    h("div", { class: "head" }, h("div", {}, h("h1", {}, job.title), h("p", { class: "muted" }, job.company || "Empresa sin indicar")),
      h("div", { class: "actions" },
        job.url && h("a", { class: "button", href: job.url, target: "_blank", rel: "noopener noreferrer" }, "Abrir original"),
        h("a", { class: "button primary", href: `#/ofertas/${id}/documentos` }, "CV y cartas"),
        h("a", { class: "button", href: `#/ofertas/${id}/editar` }, "Editar"),
        h("button", { class: "danger", onclick: remove }, "Eliminar"))),
    h("ul", { class: "facts" }, facts(job, ctx.vocabulary).map((f) => h("li", {}, f)), job.closes_at && h("li", {}, `Cierra el ${date(job.closes_at)}`), h("li", {}, `Fuente: ${job.source}`)),
    h("div", { class: "split" },
      h("section", { class: "panel" }, h("h2", {}, "Compatibilidad"),
        h("div", { class: "overview" }, dial(job, 180), h("div", {},
          h("p", { class: "big" }, job.score == null ? "Sin nota" : [h("strong", {}, job.score), "/100"]), verdict(job),
          explanation(d).map((l) => h("p", {}, l)),
          h("p", { class: "muted" }, "Cada sector es un criterio: cuanto más ancho, más pesa; cuanto más largo, mejor encajas."))),
        h("ul", { class: "criteria" }, d.criteria.map(criterion))),
      h("div", {},
        h("section", { class: "panel" }, h("h2", {}, "Seguimiento"),
          h("form", { onsubmit: (e) => { e.preventDefault(); run(move, () => api(`jobs/${id}/stage`, { method: "POST", body: { stage: stage.value, applied_at: applied.value || null } }), "Estado guardado"); } },
            field("Estado", stage), field("Fecha de envío", applied, "Si la dejas vacía al marcar «Candidatura enviada», se usa hoy."), move)),
        h("section", { class: "panel" }, h("h2", {}, "Notas e historial"),
          h("form", { onsubmit: (e) => { e.preventDefault(); run(addNote, () => api(`jobs/${id}/notes`, { method: "POST", body: { text: note.value } }), "Nota añadida"); } }, field("Nota nueva", note), addNote),
          h("ol", { class: "history" }, job.events.map((e) => h("li", {}, h("time", { datetime: e.created_at }, dateTime(e.created_at)),
            h("p", {}, e.kind === "note" ? e.text : e.kind === "created" ? "Oferta añadida" : `De «${STAGES[e.from_stage]}» a «${STAGES[e.to_stage]}»`))))))),
    job.description && h("section", { class: "panel" }, h("h2", {}, "Texto de la oferta"), h("div", { class: "description" }, job.description)),
  ].filter(Boolean);
}
