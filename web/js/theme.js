// Script clásico en <head>: aplica el tema antes del primer pintado.
try {
  const saved = localStorage.getItem("jobradar-theme");
  if (saved) document.documentElement.dataset.theme = saved;
} catch { /* almacenamiento bloqueado: manda el tema del sistema */ }
