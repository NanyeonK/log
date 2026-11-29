export default function remarkImages(imageBase) {
  return (tree) => {
    const definitions = new Map();
    function collect(node) {
      if (node.type === 'definition') definitions.set(node.identifier.toLowerCase(), node);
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
        if (child.type === 'image' && child.url.startsWith('images/')) child.url = `${imageBase}/${child.url.slice(7)}`;
        visit(child);
        if (child.type !== 'paragraph' || !child.children.some((part) => part.type === 'image')) return [child];
        const blocks = [];
        let inline = [];
        const flush = () => { if (inline.length) { blocks.push({ type: 'paragraph', children: inline }); inline = []; } };
        for (const part of child.children) {
          if (part.type !== 'image') { inline.push(part); continue; }
          flush();
          const children = [part];
          if (part.alt) children.push({ type: 'paragraph', data: { hName: 'figcaption' }, children: [{ type: 'text', value: part.alt }] });
          blocks.push({ type: 'paragraph', data: { hName: 'figure' }, children });
        }
        flush();
        return blocks;
      });
    }
    visit(tree);
  };
}
