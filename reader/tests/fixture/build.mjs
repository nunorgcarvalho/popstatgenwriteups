// Build the interface fixture into a self-contained site folder.
//
//   node reader/tests/fixture/build.mjs [OUT]
//
// OUT defaults to /n/scratch/users/<u>/<user>/psgw_reader/fixture. The folder has the layout of a
// real build (design 2.3): index.html, assets/ (the reader's static files and KaTeX's stylesheet
// and fonts), data/glossary.js. Math written as `data-fixture-tex` in page.html is typeset here
// with KaTeX, as the converter does at build time; any KaTeX error stops the build.

import { createRequire } from 'node:module';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const readerDir = path.resolve(here, '..', '..');
const require = createRequire(path.join(readerDir, 'package.json'));
const katex = require('katex');

const user = os.userInfo().username;
const out = path.resolve(process.argv[2] ||
  path.join('/n/scratch/users', user[0], user, 'psgw_reader', 'fixture'));

const macros = {
  '\\E': '\\operatorname{E}',
  '\\Var': '\\operatorname{Var}',
  '\\Cov': '\\operatorname{Cov}',
  '\\gl': '\\htmlData{gloss=#1}{#2}',
};

function typeset(tex, displayMode) {
  return katex.renderToString(tex, {
    displayMode, throwOnError: true, trust: true, output: 'html',
    strict: (code) => (code === 'htmlExtension' ? 'ignore' : 'error'),
    macros: { ...macros },
  });
}

const entities = { '&amp;': '&', '&lt;': '<', '&gt;': '>', '&quot;': '"', '&#39;': "'" };
const decode = (s) => s.replace(/&(amp|lt|gt|quot|#39);/g, (m) => entities[m]);
const escapeHtml = (s) => s.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

// The TeX as the author wrote it: drop the fixture's \gl{id}{...} wrapper, keep its body.
function authorTex(tex) {
  let outTex = '';
  let i = 0;
  while (i < tex.length) {
    if (tex.startsWith('\\gl{', i)) {
      const idEnd = tex.indexOf('}', i);
      let depth = 0;
      let j = idEnd + 1;
      const start = j + 1;
      for (; j < tex.length; j++) {
        if (tex[j] === '{') depth++;
        else if (tex[j] === '}' && --depth === 0) break;
      }
      outTex += authorTex(tex.slice(start, j));
      i = j + 1;
    } else {
      outTex += tex[i++];
    }
  }
  return outTex;
}

// A numbered line of a multi-line display: \tag{\htmlId{<id>}{<number>}} gives an `enclosing`
// span with the id around the number; the contract adds its type and number.
function markLines(html) {
  return html.replace(
    /<span class="enclosing" id="([^"]+)"><span class="mord">([^<]+)<\/span>/g,
    (_, id, num) => `<span class="enclosing" id="${id}" data-type="equation" data-number="${num}"><span class="mord">${num}</span>`);
}

let page = fs.readFileSync(path.join(here, 'page.html'), 'utf8');
let count = 0;

// Inline math: <span class="math" data-fixture-tex="..."></span>
page = page.replace(/<span class="math" data-fixture-tex="([^"]*)"><\/span>/g, (_, raw) => {
  const tex = decode(raw);
  count++;
  return `<span class="math" data-tex="${escapeHtml(authorTex(tex))}">${typeset(tex, false)}</span>`;
});

// Displays: <div class="display" ... data-fixture-tex="..."></div>
page = page.replace(/<div class="display"([^>]*?)\s+data-fixture-tex="([^"]*)"><\/div>/g, (_, attrs, raw) => {
  const tex = decode(raw);
  count++;
  return `<div class="display"${attrs.replace(/\s+/g, ' ')}>${markLines(typeset(tex, true))}</div>`;
});

if (/data-fixture-tex=/.test(page.replace(/<!--[\s\S]*?-->/g, ''))) {
  throw new Error('fixture: some data-fixture-tex was not typeset (check the markup pattern)');
}

// The glossary data file.
function richText(s) {
  return s.split(/(\$[^$]*\$)/).map((part) =>
    part.startsWith('$') && part.endsWith('$') && part.length > 1
      ? typeset(part.slice(1, -1), false)
      : escapeHtml(part)).join('');
}
const gl = JSON.parse(fs.readFileSync(path.join(here, 'glossary.json'), 'utf8'));
const entries = {};
for (const e of gl.entries) {
  entries[e.id] = {
    term: e.term,
    symbol: e.symbol ? typeset(e.symbol, false) : null,
    kind: e.kind,
    definition: richText(e.definition),
    domain: e.domain ? typeset(e.domain, false) : null,
    forms: (e.forms || []).map((f) => typeset(f, false)),
    related: e.related || [],
    draft: !!e.draft,
    home: e.home || null,
  };
}
const glossaryJs = 'reader.register("glossary", ' + JSON.stringify({
  schema: 'psgw.reader_glossary/1',
  order: gl.entries.map((e) => e.id),
  entries,
}) + ');\n';

// Write the site.
fs.rmSync(out, { recursive: true, force: true });
fs.mkdirSync(path.join(out, 'assets', 'katex'), { recursive: true });
fs.mkdirSync(path.join(out, 'data'), { recursive: true });
fs.writeFileSync(path.join(out, 'index.html'), page);
fs.writeFileSync(path.join(out, 'data', 'glossary.js'), glossaryJs);
const staticDir = path.join(readerDir, 'static');
for (const f of fs.readdirSync(staticDir)) {
  fs.copyFileSync(path.join(staticDir, f), path.join(out, 'assets', f));
}
const katexDist = path.join(path.dirname(require.resolve('katex/package.json')), 'dist');
fs.copyFileSync(path.join(katexDist, 'katex.min.css'), path.join(out, 'assets', 'katex', 'katex.min.css'));
fs.cpSync(path.join(katexDist, 'fonts'), path.join(out, 'assets', 'katex', 'fonts'), { recursive: true });

console.log(`fixture: ${count} formulas typeset, ${gl.entries.length} glossary entries -> ${out}`);
