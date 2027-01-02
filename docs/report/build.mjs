// Prints docs/REPORT.md as PDF: node docs/report/build.mjs OUT.pdf      (CHROME and PUPPETEER name a headless Chrome and puppeteer-core)
import fs from 'node:fs';
import { createRequire } from 'node:module';
const here = new URL('.', import.meta.url).pathname;
const esc = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
const inline = (s) => s.split(/(`[^`]+`)/).map((p) => p[0] === '`' ? `<code>${esc(p.slice(1, -1))}</code>` :
  esc(p).replace(/\[([^\]]+)\]\((https?:[^)]+)\)/g, '<a href="$2">$1</a>').replace(/&lt;(https?:[^ ]+?)&gt;/g, '<a href="$1">$1</a>')
    .replace(/\*\*(.+?)\*\*/g, '<b>$1</b>').replace(/\*(.+?)\*/g, '<i>$1</i>')).join('');
const cells = (l) => l.trim().slice(1, -1).split('|').map((c) => inline(c.trim()));
const blocks = fs.readFileSync(here + '../REPORT.md', 'utf8').trim().split(/\n{2,}/).map((b) => {
  const l = b.split('\n');
  const h = b.match(/^(#+) (.*)$/);
  if (h) return `<h${h[1].length}>${inline(h[2])}</h${h[1].length}>`;
  if (b[0] === '|') return `<table><thead><tr>${cells(l[0]).map((c) => `<th>${c}</th>`).join('')}</tr></thead><tbody>${l.slice(2).map((r) => `<tr>${cells(r).map((c) => `<td>${c}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
  if (/^- /.test(b)) return `<ul>${l.map((x) => `<li>${inline(x.slice(2))}</li>`).join('')}</ul>`;
  if (/^\d+\. /.test(b)) return `<ol>${l.map((x) => `<li>${inline(x.replace(/^\d+\. /, ''))}</li>`).join('')}</ol>`;
  return `<p>${inline(b)}</p>`;
});
const html = `<!doctype html><html lang="en"><meta charset="utf-8"><title>Porting an operating system from Rust to Blood</title><style>
@page{size:A4;margin:22mm 20mm}body{font:11pt/1.5 "Noto Serif","Source Serif 4",serif;color:#111;margin:0}
h1{font-size:23pt;line-height:1.2;margin:0 0 14pt}h2{font-size:15pt;margin:20pt 0 6pt}h3{font-size:12.5pt;margin:16pt 0 6pt}
h1,h2,h3{break-after:avoid}p{margin:0 0 8pt;orphans:2;widows:2}ul,ol{margin:0 0 8pt;padding-left:22pt}li{margin-bottom:3pt}
table{border-collapse:collapse;width:100%;font-size:9.5pt;margin:4pt 0 12pt}th{text-align:left;border-bottom:1.2pt solid #111}
th,td{padding:5pt 6pt;vertical-align:top}td{border-bottom:.6pt solid #888}tr{break-inside:avoid}thead{display:table-header-group}
code{font:.86em "Noto Sans Mono","DejaVu Sans Mono",monospace}a{color:inherit;text-decoration:none}</style>${blocks.join('\n')}</html>`;
const pptr = createRequire(process.env.PUPPETEER)('puppeteer-core');
const browser = await (pptr.default ?? pptr).launch({ executablePath: process.env.CHROME });
try {
  const page = await browser.newPage();
  await page.setContent(html, { waitUntil: 'load' });
  await page.pdf({ path: process.argv[2], preferCSSPageSize: true, printBackground: true, outline: true, tagged: true, displayHeaderFooter: true,
    headerTemplate: '<span></span>', footerTemplate: '<div style="font-size:8px;width:100%;text-align:center"><span class="pageNumber"></span></div>' });
} finally { await browser.close(); }
