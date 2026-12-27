import { api, setCsrf } from "../api.js";
import { busy, checked, checks, dialog, field, formError, h, select, toast } from "../dom.js";
import { CRITERIA, plural } from "../format.js";

function preferences(p, v) {
  const groups = {
    modalities: checks("Modalidad", Object.entries(v.modalities), p.modalities),
    contracts: checks("Contrato", Object.entries(v.contracts), p.contracts),
    workdays: checks("Jornada", Object.entries(v.workdays), p.workdays),
    sectors: checks("Sectores prioritarios", v.sectors.map((s) => [s, s]), p.sectors),
  };
  const locations = h("textarea", { rows: 6, value: p.locations.join("\n") });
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
    field("Qué necesitas en el puesto", text, "Se guarda cifrado. No influye en la nota, no se envía a la IA ni aparece en los documentos; solo sale en tu exportación de datos. Vacío, se borra."), error.node, save));
}

function account(ctx) {
  const current = h("input", { type: "password", autocomplete: "current-password", required: true });
  const next = h("input", { type: "password", autocomplete: "new-password", required: true, minlength: 12, maxlength: 128 });
  const save = h("button", {}, "Cambiar contraseña");
  const error = formError();
  const change = (e) => {
    e.preventDefault();
    error.clear();
    busy(save, async () => {
      try {
        setCsrf((await api("auth/password", { method: "POST", body: { current: current.value, new: next.value } })).csrf_token);
        e.target.reset();
        toast("Contraseña cambiada. Las demás sesiones se han cerrado.");
      } catch (err) { error.show(err); }
    });
  };
  const logout = async () => { try { await api("auth/logout", { method: "POST" }); } catch (e) { toast(e.message); } ctx.session = null; ctx.loaded = false; await ctx.start(); };
  const remove = () => {
    const password = h("input", { type: "password", autocomplete: "current-password", required: true });
    dialog("Borrar cuenta y datos", [h("p", {}, "Se borran tu perfil, tus ofertas, las notas y el historial. No se puede deshacer. Descarga antes tus datos si quieres conservarlos."), field("Contraseña", password)], "Borrar todo", async () => {
      await api("account/delete", { method: "POST", body: { password: password.value } });
      ctx.session = null;
      ctx.loaded = false;
      await ctx.start();
    }, { danger: true });
  };
  return h("section", { class: "panel" }, h("h2", {}, "Cuenta"), h("p", {}, ctx.session.email),
    h("form", { onsubmit: change }, h("div", { class: "cols" }, field("Contraseña actual", current), field("Contraseña nueva", next, "Al menos 12 caracteres.")), error.node, save),
    h("div", { class: "actions" }, h("a", { class: "button", href: "/api/account/export", download: "jobradar-datos.json" }, "Descargar mis datos"),
      h("button", { onclick: logout }, "Cerrar sesión"), h("button", { class: "danger", onclick: remove }, "Borrar cuenta y datos")));
}

function ai(status) {
  const names = { ollama: "Ollama", openai: "OpenAI" };
  const s = status.settings;
  const provider = select([["none", "Ninguna"], ["ollama", "Ollama, en este equipo"], ["openai", "OpenAI, externo"]], s.provider, { onchange: () => fill() });
  const models = { extract_model: h("select", {}), write_model: h("select", {}) };
  const consent = h("input", { type: "checkbox", checked: s.external_consent });
  const note = h("p", { role: "status" });
  const choice = h("div", { class: "cols" }, field("Modelo para leer ofertas", models.extract_model), field("Modelo para redactar", models.write_model, "Uno más grande redacta mejor, pero tarda más."));
  const allow = h("div", {}, h("label", { class: "inline" }, consent, "Autorizo a enviar a OpenAI el texto de la oferta y mi perfil profesional"),
    h("small", {}, "No se envían tu nombre, contacto ni adaptaciones del puesto. Revisa que el detalle de tu experiencia no incluya datos que quieras reservar."));
  const save = h("button", {}, "Guardar IA");
  const error = formError();
  function fill() {
    const p = provider.value;
    const list = status.providers[p] ?? [];
    choice.hidden = p === "none";
    allow.hidden = p !== "openai";
    for (const [key, node] of Object.entries(models)) {
      const saved = p === s.provider ? s[key] : "";
      const all = saved && !list.includes(saved) ? [saved, ...list] : list;
      node.replaceChildren(h("option", { value: "" }, "Elige un modelo"), ...all.map((m) => h("option", { value: m }, m)));
      node.value = saved;
    }
    note.textContent = p === "none" ? "Sin IA, la lectura usa reglas y los documentos, plantillas."
      : p === "openai" && !status.has_openai_key ? "Falta JOBRADAR_OPENAI_API_KEY en el archivo .env. Añádela y ejecuta docker compose up -d."
        : status.errors[p] ? `${names[p]}: ${status.errors[p]}`
          : list.length ? "" : "Ollama responde, pero no tiene modelos. Descarga uno, por ejemplo: ollama pull qwen2.5:3b";
  }
  fill();
  return h("form", { class: "form", onsubmit: (e) => {
    e.preventDefault();
    error.clear();
    busy(save, async () => {
      try {
        Object.assign(s, await api("ai", { method: "PUT", body: { provider: provider.value, extract_model: models.extract_model.value, write_model: models.write_model.value, external_consent: consent.checked } }));
        toast("Configuración de IA guardada");
      } catch (err) { error.show(err); }
    });
  } }, h("section", { class: "panel" }, h("h2", {}, "Inteligencia artificial"), field("Proveedor", provider), note, choice, allow, error.node, save));
}

function theme() {
  const change = (e) => {
    const value = e.target.value;
    if (value) document.documentElement.dataset.theme = value; else delete document.documentElement.dataset.theme;
    try { if (value) localStorage.setItem("jobradar-theme", value); else localStorage.removeItem("jobradar-theme"); } catch { toast("El navegador no permite recordar el tema"); }
  };
  return h("section", { class: "panel" }, h("h2", {}, "Apariencia"), field("Tema", select([["", "Como el sistema"], ["light", "Claro"], ["dark", "Oscuro"]], document.documentElement.dataset.theme, { onchange: change })));
}

export async function settingsView(ctx) {
  const [p, a, i] = await Promise.all([api("preferences"), api("accessibility"), api("ai")]);
  return [h("h1", {}, "Ajustes"), preferences(p, ctx.vocabulary), ai(i), accessibility(a), theme(), account(ctx)];
}
