import { s } from "./dom.js";

/**
 * Radar de compatibilidad. Cada sector es un criterio: el ángulo es su peso y el radio, su valor.
 * Un sector sin relleno y con borde discontinuo no tiene datos.
 */
export function dial(job, size) {
  const R = 50;
  const total = job.score_detail.criteria?.reduce((n, c) => n + c.weight, 0) || 1;
  const point = (r, a) => `${(R + r * Math.sin(a)).toFixed(2)} ${(R - r * Math.cos(a)).toFixed(2)}`;
  const wedge = (r, a, b) => (b - a > 6.283
    ? `M${R} ${R - r}A${r} ${r} 0 1 1 ${R - 0.01} ${R - r}Z`
    : `M${R} ${R}L${point(r, a)}A${r} ${r} 0 ${b - a > Math.PI ? 1 : 0} 1 ${point(r, b)}Z`);
  let angle = 0;
  const sectors = (job.score_detail.criteria ?? []).filter((c) => c.weight > 0).map((c) => {
    const start = angle;
    angle += (c.weight / total) * Math.PI * 2;
    return [
      s("path", { d: wedge(48, start, angle), class: c.value == null ? "track unknown" : "track" }),
      c.value ? s("path", { d: wedge(48 * c.value, start, angle), class: "echo" }) : null,
    ];
  });
  const verdict = job.score_detail.verdict ?? "sin_datos";
  return s("svg", {
    viewBox: "0 0 100 100", width: size, height: size, class: `dial ${verdict}`, "aria-hidden": "true",
  }, sectors);
}
