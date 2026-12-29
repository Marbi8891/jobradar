import { api, connect } from "./api.js";
import { h, s, toast } from "./dom.js";
import { boardView } from "./views/board.js";
import { dashboardView } from "./views/dashboard.js";
import { documentsView } from "./views/documents.js";
import { frontView } from "./views/front.js";
import { jobView } from "./views/job.js";
import { jobFormView } from "./views/job-form.js";
import { jobsView } from "./views/jobs.js";
import { profileView } from "./views/profile.js";
import { settingsView } from "./views/settings.js";

const NAV = [
  ["#/panel", "Panel", "M4 13h6V4H4zM14 20h6v-9h-6zM4 20h6v-3H4zM14 7h6V4h-6z"],
  ["#/ofertas", "Ofertas", "M4 8h16v11H4zM9 8V5h6v3M4 13h16"],
  ["#/seguimiento", "Seguimiento", "M4 4h4v16H4zM10 4h4v10h-4zM16 4h4v13h-4z"],
  ["#/perfil", "Perfil", "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4 20c1-4 4-5 8-5s7 1 8 5"],
  ["#/ajustes", "Ajustes", "M4 7h9M17 7h3M4 17h3M11 17h9M15 5v4M9 15v4"],
];
const ROUTES = [
  [/^\/(?:panel)?$/, dashboardView, "#/panel"],
  [/^\/ofertas$/, jobsView, "#/ofertas"],
  [/^\/ofertas\/nueva$/, jobFormView, "#/ofertas"],
  [/^\/ofertas\/(\d+)$/, jobView, "#/ofertas"],
  [/^\/ofertas\/(\d+)\/editar$/, jobFormView, "#/ofertas"],
  [/^\/ofertas\/(\d+)\/documentos$/, documentsView, "#/ofertas"],
  [/^\/seguimiento$/, boardView, "#/seguimiento"],
  [/^\/perfil$/, profileView, "#/perfil"],
  [/^\/ajustes$/, settingsView, "#/ajustes"],
];
const root = document.getElementById("app");
const ctx = { vocabulary: null, session: null, start, go: (hash) => { location.hash = hash; }, refresh: render };
let main = null;
let search = null;
let turn = 0;

function shell() {
  document.body.className = "";
  main = h("main", { id: "main", tabindex: "-1" });
  search = h("input", { type: "search", name: "q", "aria-label": "Buscar entre tus ofertas", maxlength: 300, placeholder: "Ej.: administrativo híbrido en Getafe" });
  root.replaceChildren(
    h("header", { class: "side" },
      h("a", { class: "brand", href: "#/" }, h("img", { src: "icon.svg", alt: "", width: 32, height: 32 }), "JOBRADAR"),
      h("nav", { "aria-label": "Principal" }, NAV.map(([href, label, d]) => h("a", { href }, s("svg", { viewBox: "0 0 24 24", width: 20, height: 20, "aria-hidden": "true" }, s("path", { d })), label))),
      !window.claude && h("a", { class: "about", href: "#/inicio" }, "Qué es JOBRADAR"),
      h("claude-share", { hidden: true }, h("button", {}, "Compartir"))),
    h("div", { class: "page" },
      h("section", { class: "top", "aria-label": "Buscar y añadir" },
        h("form", { role: "search", onsubmit: (e) => { e.preventDefault(); ctx.go(`#/ofertas?q=${encodeURIComponent(search.value.trim())}`); } },
          search, h("button", {}, "Buscar")),
        h("a", { class: "button primary", href: "#/ofertas/nueva" }, "Añadir oferta")),
      main));
}

async function render() {
  if (!ctx.session?.email) return;
  const mine = ++turn;
  const [path, query = ""] = (location.hash.slice(1) || "/").split("?");
  const params = new URLSearchParams(query);
  // La portada recibe a quien aún no ha guardado nada; después, la raíz abre el panel.
  if (!window.claude && (path === "/inicio" || (path === "/" && !(await api("dashboard")).total && !(await api("profile")).items.length))) {
    if (mine !== turn) return;
    main = null;
    document.body.className = "site";
    root.replaceChildren(...frontView(ctx));
    document.title = "JOBRADAR | Compara ofertas de empleo con tu perfil";
    scrollTo(0, 0);
    ctx.loaded = true;
    return;
  }
  if (mine !== turn) return;
  if (!main) shell();
  const route = ROUTES.find(([pattern]) => pattern.test(path));
  search.value = params.get("q") ?? "";
  for (const a of root.querySelectorAll("nav a")) {
    if (a.getAttribute("href") === route?.[2]) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  }
  let view;
  try {
    view = route
      ? await route[1](ctx, { id: path.match(route[0])[1], params })
      : [h("h1", {}, "Esta página no existe"), h("a", { href: "#/panel" }, "Ir al panel")];
  } catch (error) {
    if (error.status === undefined) console.error(error);
    view = [h("h1", {}, "No se ha podido cargar"), h("p", {}, error.message), h("button", { onclick: render }, "Reintentar")];
  }
  if (mine !== turn || !main) return; // ya se ha navegado a otra página
  main.replaceChildren(...[view].flat());
  const heading = main.querySelector("h1");
  document.title = `${heading?.textContent ?? "JOBRADAR"} | JOBRADAR`;
  if (heading && ctx.loaded) { heading.tabIndex = -1; heading.focus({ preventScroll: true }); scrollTo(0, 0); }
  ctx.loaded = true;
}

function status(title, text, retry) {
  root.replaceChildren(h("main", { class: "auth" }, h("img", { src: "icon.svg", alt: "", width: 48, height: 48 }), h("h1", {}, title), h("p", { role: "status" }, text), retry ? h("button", { onclick: start }, "Reintentar") : null));
}

async function start() {
  status("JOBRADAR", "Abriendo tus datos…");
  try {
    await connect((message) => toast(message));
    ctx.session = { email: "yo" };
    ctx.vocabulary ??= await api("vocabulary");
  } catch (error) {
    status("No se han podido abrir tus datos", error.message, true);
    return;
  }
  main = null;
  await render();
}

// Una versión nueva recarga la página: conserva la vista y la oferta a medio escribir.
const hot = window.claude?.hot;
addEventListener("input", () => {
  const form = document.querySelector("main .form");
  hot?.snapshot(() => ({ hash: location.hash, draft: form ? [...form.querySelectorAll("[data-draft]")].map((n) => n.value) : [] }));
});
async function boot(saved) {
  if (saved?.hash && !location.hash) history.replaceState(null, "", saved.hash);
  await start();
  document.querySelectorAll("[data-draft]").forEach((n, i) => { if (saved?.draft?.[i]) n.value = saved.draft[i]; });
}
addEventListener("hashchange", render);
// El enlace de salto no puede usar el hash: es la ruta de la aplicación.
document.querySelector(".skip").addEventListener("click", (e) => { e.preventDefault(); document.getElementById("main")?.focus(); });
if (hot?.ready) hot.ready(boot); else boot(hot?.data);
