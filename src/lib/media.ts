import { getCollection, type CollectionEntry } from 'astro:content';
import { withBase } from './url';
import type { Lang } from './i18n';
export type Post = CollectionEntry<'posts'>;
export const languageOf = (entry: Post): Lang => entry.id.startsWith('en/') ? 'en' : 'ko';
export const slugOf = (entry: Post) => entry.id.replace(/^en\//, '');
export const homeUrl = (lang: Lang) => withBase(lang === 'en' ? '/en/' : '/');
export const postUrl = (entry: Post) => withBase(`${languageOf(entry) === 'en' ? '/en' : ''}/posts/${slugOf(entry).split('/').map(encodeURIComponent).join('/')}/`);
export const tagSegment = (tag: string) => tag.normalize('NFC').replaceAll('~', '~7E').replaceAll('%', '~25').replaceAll('.', '~2E');
export const tagUrl = (tag: string, lang: Lang) => withBase(`${lang === 'en' ? '/en' : ''}/tags/${encodeURIComponent(tagSegment(tag))}/`);
export const formatDate = (date: Date) => date.toISOString().slice(0, 10).replaceAll('-', '.');
export async function getPublished(lang?: Lang) {
  const posts = await getCollection('posts', ({ data }) => data.publish);
  const originals = new Map<string, string>();
  for (const post of posts) post.data.tags = post.data.tags.map((tag) => {
    const normalized = tag.normalize('NFC');
    const original = originals.get(normalized);
    if (original !== undefined && original !== tag) throw new Error('tags collide after NFC normalization');
    originals.set(normalized, tag);
    return normalized;
  });
  return posts.filter((post) => !lang || languageOf(post) === lang)
    .sort((a, b) => b.data.date.getTime() - a.data.date.getTime());
}
export async function tagPaths(lang: Lang) {
  const posts = await getPublished(lang);
  return [...new Set(posts.flatMap((post) => post.data.tags))].map((tag) => ({ params: { tag: tagSegment(tag) }, props: { tag, posts: posts.filter((post) => post.data.tags.includes(tag)) } }));
}
export async function postPaths(lang: Lang) {
  const all = await getPublished();
  return all.filter((post) => languageOf(post) === lang).map((entry) => ({
    params: { id: slugOf(entry) },
    props: { entry, paired: all.find((other) => languageOf(other) !== lang && slugOf(other) === slugOf(entry)) },
  }));
}
