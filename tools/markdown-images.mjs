import { unified } from 'unified';
import remarkParse from 'remark-parse';
import remarkGfm from 'remark-gfm';

let input = '';
for await (const chunk of process.stdin) input += chunk;
const { body, urls = {} } = JSON.parse(input);
const tree = unified().use(remarkParse).use(remarkGfm).parse(body);
const nodes = [], edits = [];
function walk(node, footnote = false) {
  const inside = footnote || node.type === 'footnoteDefinition';
  if (['image', 'imageReference', 'definition', 'footnoteDefinition', 'html'].includes(node.type)) {
    const item = { type: node.type, url: node.url, title: node.title, value: node.value,
      line: node.position?.start.line, footnote, position: node.position };
    if (node.type === 'image') {
      const start = node.position.start.offset, end = node.position.end.offset;
      const raw = body.slice(start, end);
      const match = raw.match(/\(\s*<?(images\/[^\s<>)]*)>?\s*\)$/);
      if (match && match[1] === node.url) {
        const at = start + match.index + match[0].indexOf(match[1]);
        item.urlStart = at; item.urlEnd = at + match[1].length;
        if (urls[node.url]) edits.push([at, item.urlEnd, urls[node.url]]);
      }
    }
    nodes.push(item);
  }
  node.children?.forEach(child => walk(child, inside));
}
walk(tree);
let rewritten = body;
for (const [a, b, value] of edits.sort((a, b) => b[0] - a[0])) rewritten = rewritten.slice(0, a) + value + rewritten.slice(b);
console.log(JSON.stringify({ nodes, body: rewritten }));
