// Dev-time: every string in the front door's script of five words or more, with the function it is in (acorn).
const acorn = require(process.env.ACORN || 'acorn');
const src = require('fs').readFileSync(0, 'utf8');
const ast = acorn.parse(src, { ecmaVersion: 'latest', sourceType: 'script' });
const out = [];
(function walk(n, fn) {
  if (!n || typeof n.type !== 'string') return;
  if ((n.type === 'FunctionDeclaration' || n.type === 'FunctionExpression' || n.type === 'ArrowFunctionExpression') && n.id) fn = n.id.name;
  if (n.type === 'VariableDeclarator' && n.id && n.id.name && n.init && /Function|Arrow/.test(n.init.type)) fn = n.id.name;
  if (n.type === 'VariableDeclarator' && n.id && n.id.name && n.init && !/Function|Arrow/.test(n.init.type)) fn = fn + '>' + n.id.name;
  let v = null;
  if (n.type === 'Literal' && typeof n.value === 'string') v = n.value;
  if (n.type === 'TemplateElement') v = n.value.cooked;
  if (v && v.trim().split(/\s+/).length >= 5 && /[a-z]/.test(v)) out.push([fn || '(top)', v.slice(0, 140)]);
  for (const k in n) { const c = n[k]; if (Array.isArray(c)) c.forEach(x => walk(x, fn)); else if (c && typeof c.type === 'string') walk(c, fn); }
})(ast, null);
process.stdout.write(JSON.stringify(out));
