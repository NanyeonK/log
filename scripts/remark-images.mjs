export default function remarkImages(imageBase) {
  return (tree) => {
    const definitions = new Map();
    function collect(node) {
      if (node.type === 'definition' && !definitions.has(node.identifier.toLowerCase())) definitions.set(node.identifier.toLowerCase(), node);
      node.children?.forEach(collect);
    }
    collect(tree);
    function visit(node) {
      if (!node.children) return;
      node.children = node.children.flatMap((child) => {
        if (child.type === 'imageReference') {
          const definition = definitions.get(child.identifier.toLowerCase());
          if (definition) child = { type: 'image', url: definition.url, title: definition.title, alt: child.alt };
        }
        if (child.type === 'image' && child.url.startsWith('images/')) child.url = `${imageBase}/${child.url.slice(7).split('/').map(encodeURIComponent).join('/')}`;
        visit(child);
        const imageOf = (part) => part.type === 'image' ? part : ['link', 'linkReference'].includes(part.type) && part.children.length === 1 && part.children[0].type === 'image' ? part.children[0] : null;
        if (child.type !== 'paragraph' || !child.children.some(imageOf)) return [child];
        const blocks = [];
        let inline = [];
        const flush = () => { if (inline.length) { blocks.push({ type: 'paragraph', children: inline }); inline = []; } };
        for (const part of child.children) {
          const image = imageOf(part);
          if (!image) { inline.push(part); continue; }
          flush();
          const children = [part];
          if (image.alt) children.push({ type: 'paragraph', data: { hName: 'figcaption' }, children: [{ type: 'text', value: image.alt }] });
          blocks.push({ type: 'paragraph', data: { hName: 'figure' }, children });
        }
        flush();
        return blocks;
      });
    }
    visit(tree);
  };
}
