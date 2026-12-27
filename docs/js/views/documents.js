import { api, exportDocument } from "../api.js";
import { busy, dialog, field, formError, h, select, toast } from "../dom.js";
import { dateTime } from "../format.js";

const KINDS = { cv: "CV adaptado", letter: "Carta de presentación", message: "Mensaje al reclutador", answer: "Respuesta a una pregunta" };
const ORIGINS = { template: "Plantilla", ai: "IA", edited: "Editado" };
const KEYWORDS = { present: ["Aparece", "good"], omitted: ["La tienes y no sale", "warn"], gap: ["No consta en tu perfil", "bad"] };

export async function documentsView(ctx, { id }) {
  const [job, first, status] = await Promise.all([api(`jobs/${id}`), api(`jobs/${id}/documents`), api("ai")]);
  let documents = first;
  let current = documents[0] ?? null;
  const ready = status.settings.provider !== "none";

  const kind = select(Object.entries(KINDS), "cv", { onchange: () => { ask.hidden = kind.value !== "answer"; } });
  const question = h("textarea", { rows: 3, maxlength: 1000 });
  const ask = field("Pregunta del proceso", question);
  ask.hidden = true;
  const withAi = h("input", { type: "checkbox", checked: ready, disabled: !ready });
  const create = h("button", { class: "primary" }, "Crear borrador");
  const progress = h("p", { role: "status" });
  const error = formError();
  const versions = h("ul", { class: "versions" });
  const editor = h("section", { class: "panel editor" });
  const checks = h("div", {});

  const generate = (e) => {
    e.preventDefault();
    error.clear();
    busy(create, async () => {
      progress.textContent = withAi.checked ? "Redactando…" : "";
      try {
        add(await api(`jobs/${id}/documents/generate`, { method: "POST", body: { kind: kind.value, use_ai: withAi.checked, question: kind.value === "answer" ? question.value : "" } }));
        progress.textContent = "Borrador creado. Revísalo antes de usarlo.";
      } catch (err) { progress.textContent = ""; error.show(err); }
    });
  };
  function add(document) { documents = [document, ...documents]; open(document); }
  function open(document) { current = document; list(); edit(); }

  function list() {
    versions.replaceChildren(...documents.map((d) => h("li", {}, h("button", { type: "button", "aria-current": d === current ? "true" : null, onclick: () => open(d) },
      h("span", {}, KINDS[d.kind]), h("span", {}, `${ORIGINS[d.origin]}, ${dateTime(d.created_at)}`)))));
  }

  function edit() {
    if (!current) {
      editor.replaceChildren(h("h2", {}, "Aún no hay documentos"), h("p", {}, "Crea un borrador. El CV sale de tu perfil: si falta algo, complétalo allí."), h("a", { class: "button", href: "#/perfil" }, "Ir al perfil"));
      checks.replaceChildren();
      return;
    }
    const doc = current;
    const text = h("textarea", { value: doc.content, maxlength: 30000, spellcheck: "true", lang: "es" });
    const save = h("button", { class: "primary" }, "Guardar versión nueva");
    const failed = formError();
    const download = (format) => h("button", { type: "button", onclick: (e) => {
      if (text.value !== doc.content) { toast("Guarda antes los cambios: se descarga la última versión guardada."); return; }
      busy(e.currentTarget, async () => { try { await exportDocument(doc.id, format); } catch (err) { toast(err.message); } });
    } }, format.toUpperCase());
    editor.replaceChildren(h("h2", {}, KINDS[doc.kind]), doc.question ? h("p", {}, `Pregunta: ${doc.question}`) : "", h("p", { class: "muted" }, `${ORIGINS[doc.origin]}${doc.model ? ` (${doc.model})` : ""}, ${dateTime(doc.created_at)}`),
      h("form", { onsubmit: (e) => {
        e.preventDefault();
        failed.clear();
        busy(save, async () => {
          try { add(await api(`jobs/${id}/documents`, { method: "POST", body: { kind: doc.kind, question: doc.question, content: text.value } })); toast("Versión guardada"); } catch (err) { failed.show(err); }
        });
      } }, field("Texto", text, "«# » es el título, «## » una sección, «### » un puesto y «- » una viñeta."), failed.node, save),
      h("div", { class: "actions" }, h("span", {}, "Descargar en:"), ["pdf", "docx", "txt"].map(download),
        h("button", { type: "button", class: "danger", onclick: () => dialog("Eliminar versión", h("p", {}, "Se borra solo esta versión. No se puede deshacer."), "Eliminar versión", async () => {
          await api(`documents/${doc.id}`, { method: "DELETE" });
          documents = documents.filter((d) => d !== doc);
          open(documents[0] ?? null);
        }, { danger: true }) }, "Eliminar")));
    review(doc);
  }

  async function review(doc) {
    let r;
    try { r = await api(`documents/${doc.id}/review`); } catch (e) { if (doc === current) checks.replaceChildren(h("p", {}, e.message)); return; }
    if (doc !== current) return; // ya se ha abierto otra versión
    checks.replaceChildren(
      h("section", { class: "panel" }, h("h2", {}, "Comprobación con tu perfil"), r.warnings.length
        ? h("ul", { class: "warnings" }, r.warnings.map((w) => h("li", {}, w))) : h("p", {}, "No se han encontrado afirmaciones sin respaldo."),
        h("p", { class: "muted" }, "Detecta herramientas, idiomas, títulos y años conocidos. No detecta empresas, logros ni funciones inventadas: léelo entero.")),
      r.keywords.length ? h("section", { class: "panel" }, h("h2", {}, "Palabras clave de la oferta"), h("ul", { class: "keywords" }, r.keywords.map((k) => {
        const [label, tone] = KEYWORDS[k.status];
        return h("li", {}, h("span", {}, k.name, k.mandatory ? "" : " (deseable)"), h("span", { class: `verdict ${tone}` }, label));
      }))) : "",
      r.diff ? h("section", { class: "panel" }, h("details", {}, h("summary", {}, "Cambios desde la versión anterior"), r.diff.length
        ? h("ul", { class: "diff" }, r.diff.map((d) => h("li", {}, d.change === "+" ? h("ins", {}, `+ ${d.text}`) : h("del", {}, `− ${d.text}`)))) : h("p", {}, "Sin cambios."))) : "");
  }

  list();
  edit();
  return [
    h("div", { class: "head" }, h("div", {}, h("h1", {}, "CV y cartas"), h("p", {}, h("a", { href: `#/ofertas/${id}` }, job.title), job.company && `, ${job.company}`))),
    h("div", { class: "split" }, editor, h("div", {},
      h("section", { class: "panel" }, h("h2", {}, "Nuevo borrador"), h("form", { onsubmit: generate }, field("Documento", kind), ask,
        ready && h("label", { class: "inline" }, withAi, "Redactar con IA"),
        ready ? h("p", { class: "muted" }, `En el CV, la IA solo escribe el resumen. Claude recibe la oferta y tu perfil, sin tu nombre ni contacto.`)
          : h("p", { class: "muted" }, "Esta versión no tiene IA: se usan plantillas."),
        h("p", { class: "muted" }, "En puestos administrativos y de atención al cliente, el CV deja fuera las herramientas y cursos técnicos que la oferta no pide."),
        error.node, create, progress)),
      h("section", { class: "panel" }, h("h2", {}, "Versiones"), versions), checks)),
  ];
}
