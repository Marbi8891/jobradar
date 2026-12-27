import { api } from "../api.js";
import { h, select, toast } from "../dom.js";
import { STAGES } from "../format.js";

export async function boardView(ctx) {
  const jobs = await api("jobs/board");
  const live = h("p", { class: "sr", role: "status" });
  const columns = {};
  const count = () => { for (const c of Object.values(columns)) c.total.textContent = c.list.childElementCount; };

  async function move(node, job, stage, picker) {
    const previous = job.stage;
    if (stage === previous) return;
    const place = (to) => { job.stage = to; picker.value = to; columns[to].list.prepend(node); count(); };
    place(stage);
    picker.focus();
    try {
      await api(`jobs/${job.id}/stage`, { method: "POST", body: { stage } });
      live.textContent = `${job.title} movida a ${STAGES[stage]}`;
    } catch (e) { place(previous); toast(e.message); }
  }
  function card(job) {
    const picker = select(Object.entries(STAGES), job.stage, { "aria-label": `Mover ${job.title} a`, onchange: (e) => move(node, job, e.target.value, picker) });
    const node = h("li", { class: "ticket", draggable: "true", ondragstart: (e) => { e.dataTransfer.setData("text/plain", String(job.id)); e.dataTransfer.effectAllowed = "move"; } },
      h("a", { href: `#/ofertas/${job.id}`, draggable: "false" }, job.title), h("p", { class: "muted" }, job.company || "Empresa sin indicar"),
      h("p", {}, job.score == null ? "Sin nota" : `${job.score}/100`), picker);
    node.move = (stage) => move(node, job, stage, picker);
    node.dataset.id = job.id;
    return node;
  }
  const board = h("div", { class: "board", tabindex: "0", role: "region", "aria-label": "Tablero, se desplaza en horizontal" }, Object.entries(STAGES).map(([stage, label]) => {
    const total = h("span", { class: "muted" });
    const list = h("ul", { "aria-label": label }, jobs.filter((j) => j.stage === stage).map(card));
    columns[stage] = { list, total };
    const column = h("section", {
      ondragover: (e) => { e.preventDefault(); column.classList.add("over"); },
      ondragleave: () => column.classList.remove("over"),
      ondrop: (e) => {
        e.preventDefault();
        column.classList.remove("over");
        board.querySelector(`[data-id="${CSS.escape(e.dataTransfer.getData("text/plain"))}"]`)?.move(stage);
      },
    }, h("h2", {}, label, " ", total), list);
    return column;
  }));
  count();
  return [h("h1", {}, "Seguimiento"), h("p", { class: "muted" }, "Arrastra una oferta o usa su desplegable. Las que muevas tú ya no cambian de estado al recalcular la nota."), live,
    jobs.length >= 500 ? h("p", {}, "Se muestran las 500 ofertas con mejor nota.") : "", board];
}
