// Lectura de ofertas de JOBRADAR, portada de app/extract.py.
// Todo ocurre en el navegador: el texto no se envía a ningún sitio.
globalThis.JR = (() => {
  const V = globalThis.VOCAB;
  const RANK = { A1: 1, A2: 2, B1: 3, B2: 4, C1: 5, C2: 6, NATIVO: 7 };
  const WORDS = { avanzado: "C1", fluido: "C1", alto: "C1", "medio-alto": "B2", medio: "B1", basico: "A2" };
  const NUM = { un: 1, una: 1, dos: 2, tres: 3, cuatro: 4, cinco: 5 };
  const strip = (s) => s.toLowerCase().normalize("NFKD").replace(/\p{M}/gu, "");
  const norm = (s) => strip(s).replace(/\s+/g, " ").trim();
  const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const cache = new Map();
  const termRe = (t) => { if (!cache.has(t)) cache.set(t, new RegExp(`(?<![\\w#+])${esc(t)}(?![\\w#+])`)); return cache.get(t); };
  const has = (n, t) => termRe(t).test(n);
  const any = (n, list) => list.some((t) => has(n, t));
  const findAll = (text, dict) => { const n = norm(text); return Object.keys(dict).filter((k) => any(n, dict[k])); };
  const places = (text) => {
    const n = norm(text);
    const f = [...V.MADRID, ...V.OTHER].filter((p) => has(n, norm(p)));
    return f.filter((p) => !f.some((q) => p !== q && has(norm(q), norm(p))));
  };

  const QTY = "(\\d+(?:[.,]\\d+)?|un|una|dos|tres|cuatro|cinco)";
  const BEFORE = new RegExp(`${QTY}(?:\\s*(?:-|a|o)\\s*\\d+)?\\s*(anos?|meses|mes)\\s*(?:minim[oa]s?\\s*)?(?:de\\s*)?experiencia`);
  const AFTER = new RegExp(`experiencia[^.;\\n]{0,60}?(?:de|minima|al menos|minimo|:)\\s*(?:de\\s*)?${QTY}(?:\\s*(?:-|a|o)\\s*\\d+)?\\s*(anos?|meses|mes)\\b`);
  const NONE = /sin experiencia|no (?:es necesaria|se requiere|hace falta|necesaria) (?:la )?experiencia|experiencia (?:no requerida|no necesaria|previa no)/;

  const modality = (n) => any(n, ["hibrido", "hibrida", "hibridas", "hibridos", "semipresencial"]) ? "hibrido"
    : any(n, ["sin teletrabajo", "no teletrabajo"]) ? "presencial"
      : any(n, ["teletrabajo", "remoto", "remota", "en remoto", "100% remoto", "remote"]) ? "remoto"
        : any(n, ["presencial", "presenciales"]) ? "presencial" : null;
  const contract = (n) => any(n, ["practicas", "beca", "becario", "becaria"]) ? "practicas"
    : any(n, ["indefinido", "indefinida", "indefinidos", "contrato fijo"]) ? "indefinido"
      : any(n, ["temporal", "temporales", "sustitucion", "duracion determinada"]) ? "temporal" : null;

  const workday = (n) => any(n, ["media jornada", "jornada parcial", "tiempo parcial", "part time", "a tiempo parcial"]) ? "parcial"
    : any(n, ["jornada completa", "tiempo completo", "full time"]) ? "completa" : null;

  function salary(n) {
    for (const line of n.split(/[\n;]|\.\s/)) {
      if (!/€|euros?|eur\b|\d\s*k\b/.test(line)) continue;
      const amounts = [...line.matchAll(/(\d{1,3}(?:[.\s]\d{3})+|\d+(?:[.,]\d+)?\s*k\b|\d{3,6})(?:,\d{2})?\s*(€|euros?|eur\b)?/g)].map(([, raw]) =>
        raw.endsWith("k") ? Math.trunc(parseFloat(raw.replace(/[k ]+$/, "").replace(/ /g, "").replace(",", ".")) * 1000) : parseInt(raw.replace(/[ .,]/g, ""), 10));
      const monthly = /mes\b|mensual|\/mes/.test(line);
      const [low, high] = monthly ? [700, 9000] : [10000, 200000];
      const ok = amounts.filter((a) => a >= low && a <= high).slice(0, 2);
      if (ok.length) {
        const pays = line.match(/\b(12|14|15) pagas/);
        const k = monthly ? (pays ? +pays[1] : 12) : 1;
        return [Math.min(...ok) * k, Math.max(...ok) * k];
      }
    }
    return [null, null];
  }
  function years(n) {
    if (NONE.test(n)) return 0;
    const m = n.match(BEFORE) || n.match(AFTER);
    if (!m) return null;
    const v = NUM[m[1]] ?? parseFloat(m[1].replace(",", "."));
    return m[2].startsWith("mes") ? Math.round((v / 12) * 10) / 10 : v;
  }
  function langLevel(n, terms) {
    for (const t of terms) {
      const at = n.match(new RegExp(`\\b${t}\\b`));
      if (!at) continue;
      const end = at.index + t.length;
      const cut = /[,;/]| y /;
      for (const w of [n.slice(end, end + 25).split(cut)[0], n.slice(Math.max(0, at.index - 22), at.index).split(cut).at(-1)]) {
        const f = w.match(/\b([abc][12])\b|\b(nativ[oa]|bilingue)\b/);
        if (f) return f[2] ? "Nativo" : f[1].toUpperCase();
        for (const [word, level] of Object.entries(WORDS)) if (has(w, word)) return level;
      }
    }
    return "";
  }

  function extract(title, description) {
    const full = norm(`${title}\n${description}`);
    const lines = description.split(/\n|;|(?<=[a-záéíóú)])\.\s/i).map((l) => l.replace(/^[ \-•*·\t]+|[ \-•*·\t]+$/g, "")).filter((l) => l.trim());
    const where = places(title).length ? places(title) : places(description);
    const inTitle = findAll(title, V.SECTORS);
    const sectors = inTitle.length ? inTitle : findAll(description, V.SECTORS);
    const [min, max] = salary([title, ...lines].map(norm).join("\n"));
    const found = new Map();
    const add = (kind, name, flags, level = "", yrs = null) => {
      const key = `${kind}|${name}`;
      const old = found.get(key);
      if (!old) { found.set(key, { kind, name, level, years: yrs, ...flags }); return; }
      old.mandatory ||= flags.mandatory;
      old.blocking ||= flags.blocking;
      old.level ||= level;
      old.years ??= yrs;
    };
    let mode = "required";
    let modeBlocking = false;
    for (const line of [title, ...lines]) {
      const n = norm(line);
      const head = n.split(":")[0];
      if (n.includes(":") || n.split(" ").length <= 5) {
        if (any(head, V.DESIRABLE)) [mode, modeBlocking] = ["desirable", false];
        else if (any(head, V.OFFER)) [mode, modeBlocking] = ["offer", false];
        else if (any(head, V.DUTIES)) [mode, modeBlocking] = ["duties", false];
        else if (any(head, V.REQUIRED) || (line.endsWith(":") && any(head, V.BLOCKING))) [mode, modeBlocking] = ["required", any(head, V.BLOCKING)];
      }
      if (mode === "offer") continue;
      const desirable = any(n, V.DESIRABLE);
      const blocking = !desirable && (any(n, V.BLOCKING) || (modeBlocking && mode === "required"));
      const flags = { mandatory: blocking || (!desirable && mode === "required"), blocking };
      for (const k of findAll(line, V.SKILLS)) add("skill", k, flags);
      for (const k of findAll(line, V.LANGUAGES)) add("language", k, flags, langLevel(n, V.LANGUAGES[k]));
      for (const k of findAll(line, V.DEGREES)) add("education", k, flags);
      for (const [k, [, terms]] of Object.entries(V.LEVELS_EDU)) if (any(n, terms)) add("education", k, flags);
      const y = years(n);
      if (y !== null) { const own = findAll(line, V.SECTORS); add("experience", (own.length ? own : sectors)[0] ?? "General", flags, "", y); }
    }
    const reqs = [...found.values()];
    const levels = reqs.filter((r) => V.LEVELS_EDU[r.name] && r.mandatory);
    const lowest = Math.min(...levels.map((r) => V.LEVELS_EDU[r.name][0]));
    for (const r of levels) if (V.LEVELS_EDU[r.name][0] > lowest) r.mandatory = r.blocking = false;
    return { location: where[0] ?? "", modality: modality(full), contract: contract(full), workday: workday(full), sector: sectors[0] ?? null, salary_min: min, salary_max: max, requirements: reqs };
  }

  const WEIGHTS = { education: 15, experience: 25, skills: 25, languages: 10, location: 10, modality: 10, salary: 5 };

  /** Tramos del texto original que corresponden a cada requisito, para subrayarlos. */
  function spans(text, checks) {
    let n = "";
    const map = [];
    for (let i = 0; i < text.length; i++) for (const c of strip(text[i])) { n += c === "\n" ? "\n" : /\s/.test(c) ? " " : c; map.push(i); }
    const out = [];
    const mark = (re, c) => { for (const m of n.matchAll(new RegExp(re.source, "g"))) out.push([map[m.index], map[m.index + m[0].length - 1] + 1, c.value]); };
    for (const c of checks) {
      if (c.kind === "experience") { for (const re of [BEFORE, AFTER, NONE]) mark(re, c); continue; }
      const terms = { skill: V.SKILLS, language: V.LANGUAGES, education: V.DEGREES }[c.kind][c.name] ?? V.LEVELS_EDU[c.name]?.[1] ?? [];
      for (const t of terms) mark(termRe(t), c);
    }
    out.sort((a, b) => a[0] - b[0] || b[1] - a[1]);
    let last = 0;
    return out.filter(([a, b]) => { if (a < last) return false; last = b; return true; });
  }
  return { extract, spans, WEIGHTS, norm, has, any, findAll, places, years, modality, contract, workday };
})();
