// Dev-time helper for tools/frontdoor_make.py: prints, as JSON, where each named function and each var/const of the
// front door's script starts and ends (acorn), so the maker replaces whole functions, never a guessed substring.
const acorn = require(process.env.ACORN || 'acorn');
const src = require('fs').readFileSync(0, 'utf8');
const ast = acorn.parse(src, { ecmaVersion: 'latest', sourceType: 'script' });
const fns = {}, vars = {};
(function walk(n) {
  if (!n || typeof n.type !== 'string') return;
  if (n.type === 'FunctionDeclaration' && n.id) (fns[n.id.name] = fns[n.id.name] || []).push([n.start, n.end]);
  if (n.type === 'VariableDeclarator' && n.id && n.id.type === 'Identifier' && n.init) (vars[n.id.name] = vars[n.id.name] || []).push([n.init.start, n.init.end]);
  for (const k in n) { const v = n[k]; if (Array.isArray(v)) v.forEach(walk); else if (v && typeof v.type === 'string') walk(v); }
})(ast);
process.stdout.write(JSON.stringify({ fns, vars }));
