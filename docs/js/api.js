// Misma interfaz que la API del servidor, resuelta en el navegador. Los datos van al espacio privado de la
// cuenta de Claude o, fuera de Claude, a IndexedDB.
import * as core from "./core.js";
import * as local from "./local.js";
import { filename, toDocx, toPdf, toTxt } from "./export.js";

export class ApiError extends Error {
  constructor(status, detail) {
    super(typeof detail === "string" ? detail : detail.message);
    this.status = status;
    this.detail = detail;
    this.errors = [];
  }
}
const fail = (status, detail) => { throw new ApiError(status, detail); };
const MESSAGES = {
  invalid_argument: "No se ha podido guardar: no tienes permiso para escribir aquí o el texto es demasiado largo.",
  quota_exceeded: "El espacio está lleno. Borra ofertas o documentos antiguos.",
  resource_exhausted: "Demasiadas operaciones seguidas. Espera unos segundos.",
  local_blocked: "Este navegador no permite guardar datos. Sal del modo privado o usa otro navegador.",
  revoked: "Se ha perdido el acceso a tus datos. Vuelve a abrir la página.",
};
const guard = async (action) => {
  try { return await action(); } catch (e) { throw new ApiError(0, MESSAGES[e?.code] ?? "No se ha podido guardar. Comprueba la conexión y prueba otra vez."); }
};

const PROFILE = { full_name: "", headline: "", city: "", contact: "", summary: "", items: [] };
const PREFERENCES = {
  roles: [],
  locations: ["Madrid"], modalities: ["remoto", "hibrido", "presencial"],
  contracts: ["indefinido", "temporal", "practicas"], workdays: ["completa", "parcial"], sectors: Object.keys(core.V.SECTORS), salary_min: null, weights: core.WEIGHTS,
};

const store = { jobs: new Map(), documents: new Map(), profile: null, preferences: null, accessibility: null };
let base = null;
let ai = null;
let files = null;
let opening = null;

/** Abre el almacén una sola vez y espera a la primera lectura confirmada. */
export function connect(onProblem) {
  opening ??= open(onProblem).catch((e) => { opening = null; throw e; });
  return opening;
}
async function open(onProblem) {
  const use = window.claude?.use ?? local.use;
  const [db, user] = await Promise.all([use("db"), use("user")]);
  const uid = await user?.id();
  if (!db || !uid) fail(0, "Inicia sesión en Claude y vuelve a abrir la página.");
  use("sample").then((s) => { ai = s; });
  use("downloads").then((d) => { files = d; });
  base = { root: `data/users/${uid}`, db };
  let live = false;
  const stops = [];
  const listen = (ref, apply) => new Promise((ok, no) => stops.push(ref.onSnapshot((snap) => { apply(snap); if (!snap.metadata.fromCache) ok(); }, (e) => { if (live) onProblem(MESSAGES[e.code] ?? "Se ha cortado la conexión con tus datos. Vuelve a abrir la página."); no(new ApiError(0, MESSAGES[e.code] ?? "Tus datos no están disponibles ahora.")); })));
  const list = (name) => listen(col(name), (snap) => { store[name] = new Map(snap.docs.map((d) => [d.id, d.data()])); });
  const one = (name) => listen(own(name), (snap) => { store[name] = snap.exists ? snap.data() : null; });
  let timer;
  const late = new Promise((_, no) => { timer = setTimeout(() => no(new ApiError(0, "Tus datos tardan en responder. Comprueba la conexión y reintenta.")), 15000); });
  try {
    await Promise.race([Promise.all([list("jobs"), list("documents"), one("profile"), one("preferences"), one("accessibility")]), late]);
    live = true;
  } catch (e) { stops.forEach((s) => s()); throw e; } finally { clearTimeout(timer); }
}
const own = (name) => base.db.doc(`${base.root}/${name}`);
const col = (name) => base.db.collection(`${base.root}/lists/${name}`);
const copy = (x) => JSON.parse(JSON.stringify(x));

// Un guardado cada vez, en orden: dos seguidos sobre lo mismo no se pisan.
let queue = Promise.resolve();
const write = (action) => { const run = queue.then(() => guard(action)); queue = run.catch(() => {}); return run; };
const save = (name, id, data) => write(async () => { await col(name).doc(id).set(data); store[name].set(id, data); });
const remove = (name, id) => write(async () => { await col(name).doc(id).delete(); store[name].delete(id); });
const saveOwn = (name, data) => write(async () => { if (data) await own(name).set(data); else await own(name).delete(); store[name] = data; });

let lastId = 0;
const newId = () => String(lastId = Math.max(lastId + 1, Date.now()));
const profile = () => copy({ ...PROFILE, ...store.profile });
const preferences = () => copy({ ...PREFERENCES, ...store.preferences });

/** La nota no se guarda: se calcula siempre con el perfil actual. */
function scored(id, job, items, prefs) {
  const detail = core.evaluate(job, items, prefs);
  const auto = { sin_datos: "pendiente", recomendada: "recomendada" }[detail.verdict] ?? "nueva";
  return { ...copy(job), id: Number(id), stage: job.stage_manual ? job.stage : auto, score: detail.score, coverage: detail.coverage, score_detail: detail, events: copy(job.events).reverse() };
}
const all = () => { const { items } = profile(), prefs = preferences(); return [...store.jobs].map(([id, j]) => scored(id, j, items, prefs)); };
const raw = (id) => store.jobs.get(id) ?? fail(404, "Esta oferta no existe");
const full = (id) => scored(id, raw(id), profile().items, preferences());
const docsOf = (id) => [...store.documents].filter(([, d]) => d.job_id === id).map(([k, d]) => ({ ...copy(d), id: Number(k) })).sort((a, b) => b.id - a.id);
const getDoc = (id) => { const d = store.documents.get(id) ?? fail(404, "Este documento no existe"); return { ...copy(d), id: Number(id) }; };
const byScore = (a, b) => (b.score ?? -1) - (a.score ?? -1) || b.id - a.id;

const FIELDS = ["title", "company", "location", "modality", "contract", "workday", "sector", "salary_min", "salary_max", "description", "source", "url", "closes_at", "requirements"];
function clean(body) {
  const job = Object.fromEntries(FIELDS.map((k) => [k, typeof body[k] === "string" ? body[k].trim() : body[k] ?? null]));
  if (job.title.length < 2) fail(422, "Escribe el puesto");
  if (job.url && !/^https?:\/\//i.test(job.url)) fail(422, "El enlace debe empezar por http:// o https://");
  if (job.salary_min && job.salary_max && job.salary_min > job.salary_max) fail(422, "El salario mínimo no puede superar al máximo");
  return job;
}
function duplicates(job, except) {
  const url = core.canonicalUrl(job.url), key = `${job.company} ${job.title} ${job.location}`;
  return [...store.jobs].filter(([id]) => id !== except).map(([id, j]) => ({ id: Number(id), title: j.title, company: j.company, same: Boolean(url && core.canonicalUrl(j.url) === url), near: core.similarity(key, `${j.company} ${j.title} ${j.location}`) })).filter((d) => d.same || d.near >= 0.55).sort((a, b) => b.same - a.same || b.near - a.near).slice(0, 5);
}

const AI_ERRORS = { rate_limited: "Has llegado al límite de uso de Claude por ahora. Prueba más tarde.", not_granted: "No has autorizado el uso de Claude en esta página. Acéptalo la próxima vez que lo pida." };
async function ask(call) {
  if (!ai) fail(400, "La IA no está disponible en esta vista.");
  try { return await call(ai); } catch (e) { throw new ApiError(502, AI_ERRORS[e?.code] ?? "Claude no ha podido responder. Prueba otra vez."); }
}

const ROUTES = [
  ["GET", /^vocabulary$/, () => ({ stages: core.STAGES, ...core.LABELS, sectors: Object.keys(core.V.SECTORS), locations: core.V.MADRID, skills: Object.keys(core.V.SKILLS), education_levels: Object.keys(core.V.LEVELS_EDU), degrees: Object.keys(core.V.DEGREES) })],
  ["GET", /^dashboard$/, () => core.dashboard(all())],
  ["GET", /^ai$/, () => ({ settings: { provider: ai ? "claude" : "none" }, local: !window.claude })],
  ["GET", /^profile$/, profile],
  ["PUT", /^profile$/, async (_, body) => { await saveOwn("profile", copy(body)); return { rescored: store.jobs.size }; }],
  ["GET", /^preferences$/, preferences],
  ["PUT", /^preferences$/, async (_, body) => {
    if (Object.values(body.weights).reduce((a, b) => a + b, 0) !== 100) fail(422, "Los pesos deben sumar 100");
    await saveOwn("preferences", copy({ ...PREFERENCES, ...body }));
    return { rescored: store.jobs.size };
  }],
  ["GET", /^accessibility$/, () => ({ text: store.accessibility?.text ?? "" })],
  ["PUT", /^accessibility$/, (_, body) => saveOwn("accessibility", body.text.trim() ? { text: body.text.trim() } : null)],
  ["GET", /^jobs\/board$/, () => all().sort(byScore).slice(0, 500)],
  ["GET", /^jobs$/, (_, __, query) => {
    const filters = core.parseQuery((query.get("q") ?? "").slice(0, 300)), stage = query.get("stage"), min = Number(query.get("min_score") ?? 0), sort = query.get("sort") ?? "score";
    const found = all().filter((j) => core.matches(j, filters) && (!stage || j.stage === stage) && (!min || j.score >= min));
    found.sort({ score: byScore, recent: (a, b) => b.id - a.id, closing: (a, b) => (a.closes_at ?? "9") < (b.closes_at ?? "9") ? -1 : (a.closes_at ?? "9") > (b.closes_at ?? "9") ? 1 : b.id - a.id }[sort]);
    const pages = Math.max(1, Math.ceil(found.length / 24)), page = Math.min(pages, Math.max(1, Number(query.get("page")) || 1));
    return { filters, total: found.length, page, pages, items: found.slice((page - 1) * 24, page * 24) };
  }],
  ["POST", /^jobs\/extract$/, async (_, { title, description, use_ai: useAi }) => {
    const found = core.extract(title, description);
    found.requirements = found.requirements.map((r) => ({ ...r, origin: "rules" }));
    if (!useAi) return found;
    const answer = await ask((s) => s.json(core.readPrompt(title, description), { cache: false }));
    let extra, discarded;
    try { [extra, discarded] = core.checkFound(answer, title, description, found.requirements); } catch (e) { fail(502, e.message); }
    return { ...found, discarded, requirements: [...found.requirements, ...extra.map((r) => ({ ...r, origin: "ai" }))] };
  }],
  ["POST", /^jobs$/, async (_, body, query) => {
    const job = clean(body), near = duplicates(job);
    const same = near.some((d) => d.same);
    if (same || (near.length && query.get("force") !== "true")) fail(409, { message: same ? "Ya tienes guardada esta oferta" : "Ya tienes una oferta muy parecida", can_force: !same, jobs: near });
    const id = newId(), now = new Date().toISOString();
    await save("jobs", id, { ...job, stage: "nueva", stage_manual: false, applied_at: null, created_at: now, events: [{ id: 1, kind: "created", from_stage: null, to_stage: null, text: "", created_at: now }] });
    return full(id);
  }],
  ["GET", /^jobs\/(\d+)$/, ([id]) => full(id)],
  ["PUT", /^jobs\/(\d+)$/, async ([id], body) => {
    const job = clean(body);
    if (duplicates(job, id).some((d) => d.same)) fail(409, "Otra oferta ya usa este enlace");
    await save("jobs", id, { ...copy(raw(id)), ...job });
    return full(id);
  }],
  ["DELETE", /^jobs\/(\d+)$/, async ([id]) => { raw(id); for (const d of docsOf(id)) await remove("documents", String(d.id)); await remove("jobs", id); }],
  ["POST", /^jobs\/(\d+)\/stage$/, async ([id], { stage, applied_at: applied }) => {
    const job = copy(raw(id)), from = full(id).stage;
    if (from !== stage) job.events.push({ id: job.events.length + 1, kind: "stage", from_stage: from, to_stage: stage, text: "", created_at: new Date().toISOString() });
    job.stage = stage;
    job.stage_manual = true;
    if (applied) job.applied_at = applied; else if (["enviada", "entrevista", "segunda_fase", "oferta"].includes(stage)) job.applied_at ??= core.today();
    await save("jobs", id, job);
    return full(id);
  }],
  ["POST", /^jobs\/(\d+)\/notes$/, async ([id], { text }) => {
    if (!text.trim()) fail(422, "Escribe la nota");
    const job = copy(raw(id));
    job.events.push({ id: job.events.length + 1, kind: "note", from_stage: null, to_stage: null, text: text.trim(), created_at: new Date().toISOString() });
    await save("jobs", id, job);
    return full(id);
  }],
  ["GET", /^jobs\/(\d+)\/documents$/, ([id]) => { raw(id); return docsOf(id); }],
  ["POST", /^jobs\/(\d+)\/documents$/, async ([id], { kind, content, question = "" }) => {
    raw(id);
    if (!content.trim()) fail(422, "El documento está vacío");
    return addDocument(id, { kind, question, content: content.trim(), origin: "edited", model: "" });
  }],
  ["POST", /^jobs\/(\d+)\/documents\/generate$/, async ([id], { kind, use_ai: useAi, question = "" }) => {
    if (kind === "answer" && !question.trim()) fail(422, "Escribe la pregunta que quieres responder");
    const job = full(id), p = profile();
    let content;
    if (useAi) {
      const r = await ask((s) => s(core.writePrompt(kind, p, p.items, job, question), { cache: false }));
      if (r.truncated || !r.text?.trim()) fail(502, "Claude ha dejado la respuesta a medias. Prueba otra vez.");
      content = core.cleanDraft(r.text, p);
      if (kind === "cv") content = core.buildCv(p, p.items, job, content);
    } else content = kind === "cv" ? core.buildCv(p, p.items, job, p.summary) : core.template(kind, p, p.items, job);
    raw(id); // pudo borrarse mientras respondía la IA
    return addDocument(id, { kind, question, content, origin: useAi ? "ai" : "template", model: useAi ? "Claude" : "" });
  }],
  ["GET", /^documents\/(\d+)\/review$/, ([id]) => {
    const doc = getDoc(id), job = full(doc.job_id), p = profile();
    const offer = [job.title, job.description, ...job.requirements.map((r) => r.name)].join("\n");
    const previous = docsOf(doc.job_id).find((d) => d.id < doc.id && d.kind === doc.kind && d.question === doc.question);
    return { warnings: core.truthWarnings(doc.content, p.items, p, offer, doc.kind === "cv"), keywords: ["cv", "letter"].includes(doc.kind) ? core.atsKeywords(doc.content, p.items, job.requirements) : [], previous_id: previous?.id ?? null, diff: previous ? core.lineDiff(previous.content, doc.content) : null };
  }],
  ["DELETE", /^documents\/(\d+)$/, async ([id]) => { getDoc(id); await remove("documents", id); }],
  ["POST", /^account\/delete$/, async () => {
    for (const name of ["documents", "jobs"]) for (const id of [...store[name].keys()]) await remove(name, id);
    for (const name of ["profile", "preferences", "accessibility"]) await saveOwn(name, null);
  }],
];
async function addDocument(jobId, data) {
  const id = newId();
  await save("documents", id, { job_id: jobId, created_at: new Date().toISOString(), ...data });
  return getDoc(id);
}

export async function api(path, { method = "GET", body } = {}) {
  const [route, query = ""] = path.split("?");
  for (const [verb, pattern, run] of ROUTES) {
    const m = verb === method && route.match(pattern);
    if (m) return (await run(m.slice(1), body, new URLSearchParams(query))) ?? null;
  }
  return fail(404, "Operación desconocida");
}

const SAVE_ERRORS = { declined: "Descarga cancelada.", rate_limited: "Ya hay una descarga pendiente de confirmar." };
async function download(name, data) {
  if (!files) fail(0, "Esta vista no permite descargas. Abre la página en un navegador.");
  try { await files.save({ filename: name, data }); } catch (e) { fail(0, SAVE_ERRORS[e?.code] ?? "No se ha podido descargar. Prueba en un navegador de escritorio."); }
}
const KINDS = { cv: "CV", letter: "Carta", message: "Mensaje", answer: "Respuesta" };
export async function exportDocument(id, format) {
  const doc = getDoc(String(id)), job = raw(doc.job_id), title = `${KINDS[doc.kind]}: ${job.title}`;
  const data = format === "txt" ? toTxt(doc.content) : await (format === "pdf" ? toPdf : toDocx)(doc.content, title);
  await download(filename([KINDS[doc.kind], job.company, job.title], format), data);
}
/** Restaura una copia. Las ofertas y documentos que ya existen con el mismo identificador se sustituyen. */
export async function importAll(text) {
  let data;
  try { data = JSON.parse(text); } catch { fail(422, "El archivo no es una copia de JOBRADAR."); }
  if (!Array.isArray(data?.jobs) || !Array.isArray(data.profile?.items)) fail(422, "El archivo no es una copia de JOBRADAR.");
  const pick = (source, model) => Object.fromEntries(Object.keys(model).map((k) => [k, source?.[k] ?? model[k]]));
  const prefs = pick(data.preferences, PREFERENCES);
  const jobs = data.jobs.map((j) => {
    if (!/^\d+$/.test(String(j.id))) fail(422, "La copia contiene una oferta sin identificador.");
    return [String(j.id), { ...clean({ ...j, title: String(j.title ?? "") }), requirements: (j.requirements ?? []).filter((r) => r?.name && r.kind), stage: core.STAGES.includes(j.stage) ? j.stage : "nueva", stage_manual: j.stage_manual ?? true, applied_at: j.applied_at ?? null, created_at: j.created_at, events: [...(j.events ?? [])].reverse() }, j.documents ?? []];
  });
  await saveOwn("profile", pick(data.profile, PROFILE));
  await saveOwn("preferences", prefs);
  if (data.accessibility) await saveOwn("accessibility", { text: String(data.accessibility) });
  for (const [id, job, documents] of jobs) {
    await save("jobs", id, job);
    for (const d of documents) if (d?.content && KINDS[d.kind] && /^\d+$/.test(String(d.id))) await save("documents", String(d.id), { job_id: id, kind: d.kind, question: d.question ?? "", content: String(d.content), origin: d.origin ?? "edited", model: d.model ?? "", created_at: d.created_at });
  }
  return jobs.length;
}
export const exportAll = () => download("jobradar-datos.json", JSON.stringify({ exported_at: new Date().toISOString(), profile: profile(), preferences: preferences(), accessibility: store.accessibility?.text ?? "", jobs: all().map((j) => ({ ...j, documents: docsOf(String(j.id)) })) }, null, 2));
