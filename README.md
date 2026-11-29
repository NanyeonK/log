# Record blog

Astro static blog with Korean and English posts, organized by tags. Node 22.12 or later is required.

## Posts

Place Korean Markdown files directly in `src/content/posts/`. Optional English translations go in `src/content/posts/en/` with the same filename. Only `publish: true` posts appear. Each language lists its own published posts newest first; a post's language switch opens its published translation, or the other language's home if none exists.

Required front matter: `title` (string), `date`, `tags` (array of strings, possibly empty), and `publish` (boolean). Optional: `summary`, `cover`, `work`, `author`, `director`, `artist`, `place`, `location`, `visited`, `tool`, `platform` (strings); `year` (number); `rating` (number from 1 to 5); and `tracks` (string array). Categories are not used. Tags retain their text in URL-encoded paths.

```yaml
---
title: Example
date: 2026-11-27
tags: [기록, film]
publish: true
summary: A short note.
cover: images/2026-11-27-example/01.jpg
rating: 4
---
```

Use `images/YYYY-MM-DD-slug/NN.jpg` for cover and Markdown body images. Put local images in `public/images/YYYY-MM-DD-slug/`. Both resolve through `PUBLIC_IMAGE_BASE`, defaulting to `/log/images` under the configured site base. Set GitHub Actions repository variable `PUBLIC_IMAGE_BASE` to the public bucket URL; an empty variable uses the in-repo path. For publisher R2 live operation set `BLOG_IMAGE_PUBLIC_BASE` to that HTTPS URL and `BLOG_IMAGE_REMOTE` to a named rclone path such as `r2:bucket/images`. The publisher checks remote SHA-256 ownership before upload. When installing the publisher outside this checkout, set `BLOG_LOG_CHECKOUT` to the checkout containing its Node dependencies. Absolute HTTP(S) image URLs remain unchanged. Standalone Markdown image alt text appears as a caption.

## Build

- `npm run build`: build real content into `dist/`, including when there are no posts.
- `npm run build:fixtures`: build synthetic fixtures from `tests/fixtures/site/` into `dist-fixtures/` in an isolated temporary work directory; real posts remain untouched.
- `npm run dev`: run Astro locally. For background operation use `astro dev --background` and `astro dev stop`, `status`, or `logs`.

The GitHub Actions workflow deploys the `main` branch. Publisher tooling and its tests are maintained separately.
