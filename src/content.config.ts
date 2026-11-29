import { defineCollection, z } from 'astro:content';
import { glob } from 'astro/loaders';
const posts = defineCollection({
  loader: glob({ pattern: ['*.md', 'en/*.md'], base: './src/content/posts', generateId: ({ entry }) => entry.replace(/\.md$/i, '') }),
  schema: z.object({
    title: z.string(), date: z.coerce.date(), tags: z.array(z.string()).refine((tags) => new Set(tags.map((tag) => tag.normalize('NFC'))).size === tags.length, 'tags collide after NFC normalization'), publish: z.boolean(),
    summary: z.string().optional(), cover: z.string().optional(), work: z.string().optional(),
    author: z.string().optional(), director: z.string().optional(), artist: z.string().optional(),
    place: z.string().optional(), location: z.string().optional(), visited: z.string().optional(),
    tool: z.string().optional(), platform: z.string().optional(), year: z.number().optional(),
    rating: z.number().min(1).max(5).optional(), tracks: z.array(z.string()).optional(),
  }),
});
export const collections = { posts };
