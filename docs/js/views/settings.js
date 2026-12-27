import { api, exportAll, importAll } from "../api.js";
import { busy, checked, checks, dialog, field, formError, h, toast } from "../dom.js";
import { CRITERIA, plural } from "../format.js";

function preferences(p, v) {
  const groups = {
    modalities: checks("Modalidad", Object.entries(v.modalities), p.modalities),
    contracts: checks("Contrato", Object.entries(v.contracts), p.contracts),
    workdays: checks("Jornada", Object.entries(v.workdays), p.workdays),
    sectors: checks("Sectores prioritarios", v.sectors.map((s) => [s, s]), p.sectors),
  };
  const locations = h("textarea", { rows: 6, value: p.locations.join("\n") });
  const roles = h("textarea", { rows: 6, value: p.roles.join("\n") });
  const salary = h("input", { type: "number", min: 0, step: 500, value: p.salary_min ?? "" });
  const total = h("p", { role: "status" });
  const weights = Object.fromEntries(Object.keys(CRITERIA).map((k) => [k, h("input", { type: "number", min: 0, max: 100, step: 1, required: true, value: p.weights[k], oninput: () => sum() })]));
  const sum = () => { const n = Object.values(weights).reduce((a, i) => a + Number(i.value), 0); total.textContent = n === 100 ? "Suman 100." : `Suman ${n}. Deben sumar 100.`; return n; };
  const error = formError();
  const save = h("button", { class: "primary" }, "Guardar preferencias");
  sum();
  const submit = (e) => {
    e.preventDefault();
    error.clear();
    busy(save, async () => {
      try {
        const body = {
          ...Object.fromEntries(Object.entries(groups).map(([k, g]) => [k, checked(g)])),
          roles: roles.value.split("\n").map((x) => x.trim()).filter(Boolean),
          locations: locations.value.split("\n").map((x) => x.trim()).filter(Boolean),
          salary_min: salary.value === "" ? null : Number(salary.value),
          weights: Object.fromEntries(Object.entries(weights).map(([k, i]) => [k, Number(i.value)])),
        };
        const { rescored } = await api("preferences", { method: "PUT", body });
        toast(`Preferencias guardadas. ${plural(rescored, "oferta recalculada", "ofertas recalculadas")}.`);
      } catch (err) { error.show(err); }
    });
  };
  return h("form", { class: "form", onsubmit: submit }, h("section", { class: "panel" }, h("h2", {}, "Preferencias de empleo"),
    Object.values(groups), h("div", { class: "cols" },
      field("Puestos que buscas", roles, "Uno por línea. El panel te da la búsqueda hecha en cada portal."),
      field("Zonas prioritarias", locations, "Una por línea. El resto de la Comunidad de Madrid puntúa 60 %."),
      field("Salario mínimo", salary, "Euros brutos al año. Vacío, el salario no puntúa.")),
    h("fieldset", {}, h("legend", {}, "Peso de cada criterio"), h("div", { class: "cols" }, Object.entries(CRITERIA).map(([k, label]) => field(label, weights[k]))), total),
    error.node, save));
}

function accessibility(data) {
  const text = h("textarea", { rows: 4, maxlength: 4000, value: data.text });
  const save = h("button", {}, "Guardar adaptaciones");
  const error = formError();
  return h("form", { class: "form", onsubmit: (e) => {
    e.preventDefault();
    error.clear();
    busy(save, async () => { try { await api("accessibility", { method: "PUT", body: { text: text.value } }); toast("Adaptaciones guardadas"); } catch (err) { error.show(err); } });
  } }, h("section", { class: "panel" }, h("h2", {}, "Adaptaciones del puesto"),
    field("Qué necesitas en el puesto", text, "Es privado. No influye en la nota, no se envía a la IA ni aparece en los documentos; solo sale en tu exportación de datos. Vacío, se borra."), error.node, save));
}

function data(local, ctx) {
  const save = (e) => busy(e.currentTarget, async () => { try { await exportAll(); } catch (err) { toast(err.message); } });
  const restore = async (e) => {
    const file = e.target.files[0];
    e.target.value = "";
    if (!file) return;
    dialog("Restaurar copia", h("p", {}, "Tu perfil y tus preferencias se sustituyen por los de la copia. Las ofertas se añaden a las que ya tienes."), "Restaurar", async () => {
      const count = await importAll(await file.text());
      toast(`Copia restaurada: ${plural(count, "oferta", "ofertas")}.`);
      await ctx.refresh();
    });
  };
  const picker = h("input", { type: "file", accept: ".json,application/json", onchange: restore });
  const remove = () => {
    const word = h("input", { type: "text", required: true, autocomplete: "off" });
    dialog("Borrar todos mis datos", [h("p", {}, "Se borran tu perfil, tus ofertas, los documentos y el historial. No se puede deshacer. Descarga antes tus datos si quieres conservarlos."), field("Escribe BORRAR para confirmar", word)], "Borrar todo", async () => {
      if (word.value.trim().toUpperCase() !== "BORRAR") throw new Error("Escribe BORRAR para confirmar");
      await api("account/delete", { method: "POST" });
      toast("Datos borrados");
      location.hash = "#/";
    }, { danger: true });
  };
  return h("section", { class: "panel" }, h("h2", {}, "Tus datos"), h("p", {}, local
      ? "Se guardan solo en este navegador: no se envían a ningún servidor ni aparecen en tus otros dispositivos. Si borras los datos del navegador, se pierden. Descarga una copia de vez en cuando."
      : "Se guardan en el espacio privado de tu cuenta de Claude dentro de esta página. Si la compartes, otra persona no ve lo tuyo."),
    field("Restaurar una copia", picker, "El archivo jobradar-datos.json que descargas aquí o en otra versión de JOBRADAR."),
    h("div", { class: "actions" }, h("button", { onclick: save }, "Descargar mis datos"), h("button", { class: "danger", onclick: remove }, "Borrar todos mis datos")));
}

export async function settingsView(ctx) {
  const [p, a, i] = await Promise.all([api("preferences"), api("accessibility"), api("ai")]);
  return [h("h1", {}, "Ajustes"), preferences(p, ctx.vocabulary), accessibility(a), data(i.local, ctx)];
}
