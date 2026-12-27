import { api } from "../api.js";
import { busy, field, formError, h } from "../dom.js";

export function authView(ctx) {
  const setup = ctx.session.setup_needed;
  const error = formError();
  const email = h("input", { type: "email", autocomplete: "username", required: true });
  const password = h("input", { type: "password", autocomplete: setup ? "new-password" : "current-password", required: true, minlength: 12, maxlength: 128 });
  const button = h("button", { class: "primary" }, setup ? "Crear cuenta" : "Iniciar sesión");
  const submit = (e) => {
    e.preventDefault();
    busy(button, async () => {
      try {
        await api(`auth/${setup ? "setup" : "login"}`, { method: "POST", body: { email: email.value, password: password.value } });
        await ctx.start();
      } catch (err) { error.show(err); }
    });
  };
  document.title = `${setup ? "Crear cuenta" : "Iniciar sesión"} | JOBRADAR`;
  return h("main", { class: "auth", id: "main" },
    h("img", { src: "/icon.svg", alt: "", width: 48, height: 48 }),
    h("h1", {}, setup ? "Crea tu cuenta de JOBRADAR" : "Entra en JOBRADAR"),
    setup && h("p", { class: "muted" }, "Es la única cuenta de esta instalación. Al crearla, el registro se cierra."),
    h("form", { onsubmit: submit }, field("Correo", email), field("Contraseña", password, setup ? "Al menos 12 caracteres. No hay recuperación por correo: guárdala en tu gestor." : null), error.node, button));
}
