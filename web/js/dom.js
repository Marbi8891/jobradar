const SVG = "http://www.w3.org/2000/svg";

function build(node, attrs, children) {
  for (const [key, value] of Object.entries(attrs ?? {})) {
    if (value == null || value === false) continue;
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key in node && ["value", "checked", "selected", "disabled", "required"].includes(key)) node[key] = value;
    else node.setAttribute(key, value === true ? "" : value);
  }
  // Los textos se insertan como nodos de texto: nunca se interpreta HTML de una oferta.
  node.append(...children.flat(Infinity).filter((c) => c != null && c !== false));
  return node;
}

export const h = (tag, attrs, ...children) => build(document.createElement(tag), attrs, children);
export const s = (tag, attrs, ...children) => build(document.createElementNS(SVG, tag), attrs, children);

let toastTimer;
export function toast(message) {
  const node = document.getElementById("toast");
  node.textContent = message;
  node.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => node.classList.remove("show"), 5000);
}

let ids = 0;
export const uid = () => `f${++ids}`;

export function field(label, control, hint) {
  control.id ||= uid();
  const note = hint && h("small", { id: `${control.id}-h` }, hint);
  if (note) control.setAttribute("aria-describedby", note.id);
  return h("div", { class: "field" }, h("label", { for: control.id }, label), control, note);
}

export function select(options, value, attrs = {}) {
  const node = h("select", attrs, options.map(([v, label]) => h("option", { value: v }, label)));
  // Conserva un valor guardado que no esté en la lista.
  if (value && !options.some(([v]) => v === value)) node.append(h("option", { value }, value));
  node.value = value ?? "";
  return node;
}

export const checks = (legend, options, selected) =>
  h("fieldset", { class: "checks" }, h("legend", {}, legend), options.map(([value, label]) =>
    h("label", {}, h("input", { type: "checkbox", value, checked: selected.includes(value) }), label)));

export const checked = (fieldset) => [...fieldset.querySelectorAll("input:checked")].map((i) => i.value);

export function formError() {
  const node = h("div", { class: "error", role: "alert", tabindex: "-1", hidden: true });
  return {
    node,
    clear() { node.hidden = true; },
    show(error) {
      node.replaceChildren(h("p", {}, error.message), error.errors?.length
        ? h("ul", {}, error.errors.map((e) => h("li", {}, e.field ? `${e.field}: ${e.message}` : e.message))) : "");
      node.hidden = false;
      node.focus();
    },
  };
}

/** Ejecuta una acción con el botón bloqueado, para que un doble clic no la repita. */
export async function busy(button, action) {
  if (button.getAttribute("aria-disabled") === "true") return;
  button.setAttribute("aria-disabled", "true");
  try { return await action(); } finally { button.removeAttribute("aria-disabled"); }
}

export function dialog(title, body, actionLabel, onAction, { danger = false } = {}) {
  const error = formError();
  const go = h("button", { type: "submit", class: danger ? "danger" : "primary" }, actionLabel);
  const id = uid();
  const node = h("dialog", { "aria-labelledby": id, onclose: () => node.remove() },
    h("form", {
      onsubmit: (e) => {
        e.preventDefault();
        busy(go, async () => {
          try { await onAction(); node.close(); } catch (err) { error.show(err); }
        });
      },
    }, h("h2", { id }, title), body, error.node,
      h("div", { class: "actions" }, h("button", { type: "button", onclick: () => node.close() }, "Cancelar"), go)));
  document.body.append(node);
  node.showModal();
}
