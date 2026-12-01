// Typeset formulas with KaTeX at build time.
//
// Usage: node render_math.mjs <in.json> <out.json>
//   in:  {"macros": {"\\E": "\\mathrm{E}", ...}, "items": [{"id": "...", "tex": "...", "display": true}]}
//   out: {"katex": "<version>", "results": [{"id": "...", "html": "..."} | {"id": "...", "error": "..."}]}
//
// Errors are thrown, never rendered in red (fidelity check F5), and KaTeX's strict mode turns
// every LaTeX incompatibility into an error, except the HTML extension (\htmlId, \htmlClass,
// \htmlData), which the converter uses on purpose for equation tags, links and glossary symbols.
import { readFileSync, writeFileSync } from 'node:fs';
import katex from 'katex';

const [, , inPath, outPath] = process.argv;
const input = JSON.parse(readFileSync(inPath, 'utf8'));

const strict = (code) => (code === 'htmlExtension' ? 'ignore' : 'error');
const trust = (ctx) => ['\\htmlId', '\\htmlClass', '\\htmlData', '\\href'].includes(ctx.command);

const results = input.items.map(({ id, tex, display }) => {
  try {
    const html = katex.renderToString(tex, {
      displayMode: !!display,
      throwOnError: true,
      strict,
      trust,
      output: 'html',
      // A fresh copy per formula, so a \gdef in one formula cannot leak into another.
      macros: { ...input.macros },
    });
    return { id, html };
  } catch (e) {
    return { id, error: String(e && e.message ? e.message : e) };
  }
});

writeFileSync(outPath, JSON.stringify({ katex: katex.version, results }));
