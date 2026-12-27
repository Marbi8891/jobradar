// Almacén para cuando la página no se abre desde Claude: IndexedDB de este navegador.
// Ofrece la misma forma que las capacidades de Claude que usa api.js, y nada más.
let opened;
const database = () => opened ??= new Promise((ok, fail) => {
  const request = indexedDB.open("jobradar", 1);
  request.onupgradeneeded = () => request.result.createObjectStore("docs");
  request.onsuccess = () => ok(request.result);
  request.onerror = () => { opened = null; fail({ code: "local_blocked" }); };
});
async function run(mode, action) {
  const db = await database();
  return new Promise((ok, fail) => {
    const tx = db.transaction("docs", mode);
    const request = action(tx.objectStore("docs"));
    tx.oncomplete = () => ok(request.result);
    tx.onabort = tx.onerror = () => fail({ code: tx.error?.name === "QuotaExceededError" ? "quota_exceeded" : "unavailable" });
  });
}

const listeners = new Set();
const channel = "BroadcastChannel" in window ? new BroadcastChannel("jobradar") : null;
const notify = () => listeners.forEach((l) => l());
if (channel) channel.onmessage = notify; // otra pestaña ha guardado algo
const changed = () => { notify(); channel?.postMessage(0); };

const snapshot = (path, data) => ({ id: path.split("/").pop(), exists: data !== undefined, data: () => data });
const listen = (read, next, error) => {
  let active = true;
  const update = () => read().then((snap) => { if (active) next({ ...snap, metadata: { fromCache: false } }); }, (e) => { if (active) error(e); });
  listeners.add(update);
  update();
  return () => { active = false; listeners.delete(update); };
};
const doc = (path) => ({
  set: async (data) => { await run("readwrite", (s) => s.put(data, path)); changed(); },
  delete: async () => { await run("readwrite", (s) => s.delete(path)); changed(); },
  onSnapshot: (next, error) => listen(async () => snapshot(path, await run("readonly", (s) => s.get(path))), next, error),
});
const collection = (path) => ({
  doc: (id) => doc(`${path}/${id}`),
  onSnapshot: (next, error) => listen(async () => {
    const range = IDBKeyRange.bound(`${path}/`, `${path}/\uffff`);
    const [keys, values] = await Promise.all([run("readonly", (s) => s.getAllKeys(range)), run("readonly", (s) => s.getAll(range))]);
    return { docs: keys.map((k, i) => snapshot(k, values[i])) };
  }, next, error),
});

const downloads = {
  async save({ filename, data }) {
    const url = URL.createObjectURL(new Blob([data]));
    const link = Object.assign(document.createElement("a"), { href: url, download: filename });
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
  },
};
const parts = { db: { doc, collection }, user: { id: async () => "local" }, downloads };
export async function use(name) {
  if (name === "db") navigator.storage?.persist?.().catch(() => {}); // pide al navegador que no borre los datos
  return parts[name] ?? null;
}
