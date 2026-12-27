export const STAGES = {
  nueva: "Nueva oferta", pendiente: "Pendiente de análisis", recomendada: "Recomendada",
  preparando: "Preparando candidatura", enviada: "Candidatura enviada", entrevista: "Entrevista",
  segunda_fase: "Segunda fase", oferta: "Oferta recibida", rechazada: "Rechazada", descartada: "Descartada",
};
export const CRITERIA = {
  education: "Formación", experience: "Experiencia", skills: "Competencias", languages: "Idiomas",
  location: "Ubicación", modality: "Modalidad", salary: "Salario",
};
export const KINDS = { education: "Formación", experience: "Experiencia", skill: "Competencia", language: "Idioma" };
export const VERDICTS = {
  recomendada: ["Recomendada", "good"], revisar: ["Para revisar", "warn"],
  baja: ["Encaje bajo", "bad"], sin_datos: ["Faltan datos", "none"],
};
export const LANGUAGE_LEVELS = ["A1", "A2", "B1", "B2", "C1", "C2", "Nativo"];

const money = new Intl.NumberFormat("es-ES", { style: "currency", currency: "EUR", maximumFractionDigits: 0, useGrouping: "always" });
const day = new Intl.DateTimeFormat("es-ES", { day: "numeric", month: "short", year: "numeric" });
const moment = new Intl.DateTimeFormat("es-ES", { dateStyle: "medium", timeStyle: "short" });

export const euros = (n) => money.format(n);
/** Una fecha sin hora («2026-12-27») se lee en hora local, no en UTC. */
export const date = (v) => day.format(new Date(v.length === 10 ? `${v}T00:00` : v));
export const dateTime = (v) => moment.format(new Date(v));
export const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;
export function salary({ salary_min: a, salary_max: b }) {
  if (!a && !b) return null;
  return a && b && a !== b ? `${euros(a)} a ${euros(b)}` : euros(b || a);
}
