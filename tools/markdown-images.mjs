import { unified } from 'unified';
import remarkParse from 'remark-parse';
import remarkGfm from 'remark-gfm';

let input = '';
for await (const chunk of process.stdin) input += chunk;
const { body, urls = {} } = JSON.parse(input);
const tree = unified().use(remarkParse).use(remarkGfm).parse(body);
const nodes = [], edits = [], codeRanges = [], imageStarts = new Set();
function walk(node, footnote = false) {
  const inside = footnote || node.type === 'footnoteDefinition';
  if (['code', 'inlineCode'].includes(node.type)) codeRanges.push([node.position.start.offset, node.position.end.offset]);
  if (['image', 'imageReference'].includes(node.type)) imageStarts.add(node.position.start.offset);
  if (['image', 'imageReference', 'linkReference', 'definition', 'footnoteDefinition', 'html', 'text'].includes(node.type)) {
    const item = { type: node.type, url: node.url, title: node.title, value: node.value,
      alt: node.alt, identifier: node.identifier, referenceType: node.referenceType,
      line: node.position?.start.line, footnote, position: node.position };
    if (node.type === 'definition') {
      const start = node.position.start.offset;
      const raw = body.slice(start, node.position.end.offset);
      const match = raw.match(/^ {0,3}\[[^\]\n]+\]:[ \t]+(images\/[^\s<>]*)$/);
      if (match && match[1] === node.url) {
        item.urlStart = start + match[0].length - match[1].length;
        item.urlEnd = item.urlStart + match[1].length;
      }
    }
    if (node.type === 'image') {
      const start = node.position.start.offset, end = node.position.end.offset;
      const raw = body.slice(start, end);
      const match = raw.match(/\((images\/[^\s<>)]*)\)$/);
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
const unmatchedImages = [];
for (let at = body.indexOf('!['); at !== -1; at = body.indexOf('![', at + 2)) {
  let backslashes = 0;
  for (let i = at - 1; i >= 0 && body[i] === '\\'; i--) backslashes++;
  if (backslashes % 2 || codeRanges.some(([start, end]) => start <= at && at < end) || imageStarts.has(at)) continue;
  unmatchedImages.push({ line: body.slice(0, at).split('\n').length });
}
const used = new Set(nodes.filter(n => n.type === 'imageReference' && n.referenceType === 'full').map(n => n.identifier));
const linked = new Set(nodes.filter(n => n.type === 'linkReference').map(n => n.identifier));
for (const node of nodes) {
  if (node.type === 'definition' && used.has(node.identifier) && !linked.has(node.identifier) && node.urlStart !== undefined && urls[node.url]) {
    edits.push([node.urlStart, node.urlEnd, urls[node.url]]);
  }
}
let rewritten = body;
for (const [a, b, value] of edits.sort((a, b) => b[0] - a[0])) rewritten = rewritten.slice(0, a) + value + rewritten.slice(b);
console.log(JSON.stringify({ nodes, unmatchedImages, body: rewritten }));
