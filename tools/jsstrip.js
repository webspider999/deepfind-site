// Dev-time: the front door's script without its comments (acorn finds them; strings and regular expressions are left whole).
// The prototype's comments describe its own versions and records; none belongs in the live page's source.
const acorn = require(process.env.ACORN || 'acorn');
const src = require('fs').readFileSync(0, 'utf8');
const cuts = [];
acorn.parse(src, { ecmaVersion: 'latest', sourceType: 'script', onComment: (block, text, start, end) => cuts.push([start, end, block]) });
let out = '', at = 0;
for (const [s, e, block] of cuts) { out += src.slice(at, s) + (block && /\n/.test(src.slice(s, e)) ? '\n' : ''); at = e; }
out += src.slice(at);
process.stdout.write(out.replace(/[ \t]+\n/g, '\n').replace(/\n{3,}/g, '\n\n'));
