import { api, connect } from "./api.js";
import { h, toast } from "./dom.js";
import { boardView } from "./views/board.js";
import { dashboardView } from "./views/dashboard.js";
import { documentsView } from "./views/documents.js";
import { jobView } from "./views/job.js";
import { jobFormView } from "./views/job-form.js";
import { jobsView } from "./views/jobs.js";
import { profileView } from "./views/profile.js";
import { settingsView } from "./views/settings.js";

const NAV = [["#/", "Panel"], ["#/ofertas", "Ofertas"], ["#/seguimiento", "Seguimiento"], ["#/perfil", "Perfil"], ["#/ajustes", "Ajustes"]];
const ROUTES = [
  [/^\/$/, dashboardView, "#/"],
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
  main = h("main", { id: "main", tabindex: "-1" });
  search = h("input", { type: "search", name: "q", "aria-label": "Buscar entre tus ofertas", maxlength: 300, placeholder: "Ej.: administrativo híbrido en Getafe" });
  root.replaceChildren(
    h("header", { class: "side" },
      h("a", { class: "brand", href: "#/" }, h("img", { src: "icon.svg", alt: "", width: 28, height: 28 }), "JOBRADAR"),
      h("nav", { "aria-label": "Principal" }, NAV.map(([href, label]) => h("a", { href }, label))),
      h("claude-share", { hidden: true }, h("button", {}, "Compartir"))),
    h("div", { class: "page" },
      h("div", { class: "top" },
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
  const route = ROUTES.find(([pattern]) => pattern.test(path));
  search.value = params.get("q") ?? "";
  for (const a of root.querySelectorAll("nav a")) {
    if (a.getAttribute("href") === route?.[2]) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  }
  let view;
  try {
    view = route
      ? await route[1](ctx, { id: path.match(route[0])[1], params })
      : [h("h1", {}, "Esta página no existe"), h("a", { href: "#/" }, "Ir al panel")];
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
  shell();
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
if (hot?.ready) hot.ready(boot); else boot(hot?.data);
