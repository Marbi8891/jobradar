// PDF, DOCX y TXT. Las bibliotecas se cargan solo cuando hacen falta.
import { norm } from "./core.js";

const loaded = {};
const script = (src) => loaded[src] ??= new Promise((ok, fail) => {
  const s = document.createElement("script");
  s.src = src;
  s.onload = ok;
  s.onerror = () => { delete loaded[src]; s.remove(); fail(new Error("No se ha podido cargar el generador de documentos. Prueba otra vez.")); };
  document.head.append(s);
});
export const blocks = (content) => content.replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g, "").split("\n").map((l) => l.trim()).map((l) => {
  for (const [p, k] of [["### ", "h3"], ["## ", "h2"], ["# ", "h1"], ["- ", "li"]]) if (l.startsWith(p)) return [k, l.slice(p.length).trim()];
  return ["p", l];
});
export const toTxt = (content) => `\ufeff${blocks(content).map(([k, t]) => (k === "li" ? `- ${t}` : t)).join("\n")}`;

const fonts = {};
async function font(name) {
  return fonts[name] ??= await fetch(`fonts/${name}.ttf`).then((r) => { if (!r.ok) throw new Error("No se ha podido cargar la tipografía del PDF."); return r.arrayBuffer(); }).then((b) => { let s = ""; for (const x of new Uint8Array(b)) s += String.fromCharCode(x); return btoa(s); });
}
export async function toPdf(content, title) {
  await script("vendor/jspdf.umd.min.js");
  const pdf = new window.jspdf.jsPDF({ unit: "mm", format: "a4" });
  for (const [name, style] of [["regular", "normal"], ["bold", "bold"]]) { pdf.addFileToVFS(`${name}.ttf`, await font(name)); pdf.addFont(`${name}.ttf`, "Atkinson", style); }
  pdf.setProperties({ title });
  pdf.setLanguage("es");
  const look = { h1: ["bold", 20, 9, 1], h2: ["bold", 13, 6.5, 1], h3: ["bold", 11, 5.6, 0], li: ["normal", 11, 5.6, 1], p: ["normal", 11, 5.6, 1] };
  let y = 24;
  const room = (h) => { if (y + h > 280) { pdf.addPage(); y = 24; } };
  for (const [kind, text] of blocks(content)) {
    if (!text) { y += 3; continue; }
    const [style, size, line, after] = look[kind];
    pdf.setFont("Atkinson", style).setFontSize(size);
    if (kind[0] === "h") room(24);
    const x = kind === "li" ? 25 : 20;
    pdf.splitTextToSize(text, 190 - x).forEach((part, i) => { room(line); if (kind === "li" && !i) pdf.text("•", 20, y); pdf.text(part, x, y); y += line; });
    y += after;
  }
  return pdf.output("blob");
}

const xml = (s) => s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
export async function toDocx(content, title) {
  await script("vendor/jszip.min.js");
  const W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"';
  const HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>';
  const style = (id, name, size, bold, before, after, extra = "") => `<w:style w:type="paragraph" w:styleId="${id}"${id === "Normal" ? ' w:default="1"' : ""}><w:name w:val="${name}"/>${id === "Normal" ? "" : '<w:basedOn w:val="Normal"/><w:next w:val="Normal"/>'}<w:pPr>${/^H/.test(id) ? "<w:keepNext/>" : ""}${extra}<w:spacing w:before="${before}" w:after="${after}"/>${/^Heading/.test(id) ? `<w:outlineLvl w:val="${id.slice(-1) - 1}"/>` : ""}</w:pPr><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/>${bold ? "<w:b/>" : ""}<w:sz w:val="${size * 2}"/><w:lang w:val="es-ES"/></w:rPr></w:style>`;
  const ids = { h1: "Title", h2: "Heading1", h3: "Heading2", li: "ListBullet", p: "Normal" };
  const body = blocks(content).filter(([, t]) => t).map(([k, t]) => `<w:p><w:pPr><w:pStyle w:val="${ids[k]}"/></w:pPr><w:r><w:t xml:space="preserve">${xml(t)}</w:t></w:r></w:p>`).join("");
  const zip = new window.JSZip();
  zip.file("[Content_Types].xml", `${HEAD}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/><Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/><Override PartName="/word/numbering.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.numbering+xml"/><Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/></Types>`);
  const rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships";
  zip.file("_rels/.rels", `${HEAD}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="r1" Type="${rel}/officeDocument" Target="word/document.xml"/><Relationship Id="r2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/></Relationships>`);
  zip.file("docProps/core.xml", `${HEAD}<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>${xml(title)}</dc:title></cp:coreProperties>`);
  zip.file("word/_rels/document.xml.rels", `${HEAD}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="r1" Type="${rel}/styles" Target="styles.xml"/><Relationship Id="r2" Type="${rel}/numbering" Target="numbering.xml"/></Relationships>`);
  zip.file("word/numbering.xml", `${HEAD}<w:numbering ${W}><w:abstractNum w:abstractNumId="0"><w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:lvlText w:val="•"/><w:lvlJc w:val="left"/><w:pPr><w:ind w:left="360" w:hanging="260"/></w:pPr></w:lvl></w:abstractNum><w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num></w:numbering>`);
  zip.file("word/styles.xml", `${HEAD}<w:styles ${W}>${style("Normal", "Normal", 11, false, 0, 120)}${style("Title", "Title", 20, true, 0, 60)}${style("Heading1", "heading 1", 13, true, 240, 80)}${style("Heading2", "heading 2", 11, true, 120, 20)}${style("ListBullet", "List Bullet", 11, false, 0, 60, '<w:numPr><w:numId w:val="1"/></w:numPr>')}</w:styles>`);
  zip.file("word/document.xml", `${HEAD}<w:document ${W}><w:body>${body}<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134" w:header="567" w:footer="567" w:gutter="0"/></w:sectPr></w:body></w:document>`);
  return zip.generateAsync({ type: "blob" });
}
export const filename = (parts, ext) => `${norm(parts.join(" ")).replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 80)}.${ext}`;
