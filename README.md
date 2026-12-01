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

Use `images/YYYY-MM-DD-slug/NN.jpg` for cover and Markdown body images. Put local images in `public/images/YYYY-MM-DD-slug/`. Both resolve through `PUBLIC_IMAGE_BASE`, defaulting to `/log/images` under the configured site base. `PUBLIC_IMAGE_BASE` is optional for local builds and fixtures. For publisher R2 live operation set `BLOG_IMAGE_PUBLIC_BASE` to that HTTPS URL and `BLOG_IMAGE_REMOTE` to a named rclone path such as `r2:bucket/images`. Both sinks use immutable names `<folder>/<first 12 SHA-256 hex>-<file>` and never delete images; repo publication uses `public/images/` and relative `images/` references, while R2 publication uses absolute URLs. When installing the publisher outside this checkout, set `BLOG_LOG_CHECKOUT` to the checkout containing its Node dependencies. HTTPS cover URLs remain unchanged. Standalone Markdown image alt text appears as a caption.

## Publisher

Threat model: Exactly one publisher instance runs, under its lock. The R2 bucket prefix is written only by this publisher. Operator-set configuration (environment values, rclone config, site build settings) is trusted and validated only for obvious mistakes. Vault content is owner-written and may be malformed or half-saved; never trust it for paths.

Post body images must use inline `![alt](images/<folder>/<file>)`, without a title. Destination must be literal, with no angle brackets. Folder and file segments contain only Unicode letters, digits, dot, underscore, or hyphen; spaces and parentheses are excluded to keep parsing and URL handling unambiguous. Extensions: jpg, jpeg, png, webp, gif, avif. Reference images, image definitions, footnote images, wiki embeds in text, and all raw HTML nodes, including comments, are rejected. Publisher trims leading and trailing body whitespace like Astro before validation, rewriting, and publication. Cover uses the same path form or an HTTPS URL. Markdown publication uses YAML boolean `publish: true`; explicit withdrawal also accepts unquoted `publish: false` or `publish: no`, case-insensitively. Ulysses publication uses a dated `publish` footer; withdrawal uses `publish: false` or `publish: no`.

### Go-live runbook

Merging this branch removes the category route required by the installed publisher in live mode. Merge to main and replace `~/bin/blog-publish` as one go-live step, after owner approval.

1. Review branch and offline checks; obtain owner approval for the combined go-live.
2. Merge this branch to site `main` and update the site checkout.
3. Install the reviewed `tools/blog-publish` and `tools/markdown-images.mjs` together; set `BLOG_LOG_CHECKOUT` to the updated site checkout containing dependencies and helper.
4. Set `BLOG_IMAGE_SINK=repo`, or set `BLOG_IMAGE_SINK=r2`, `BLOG_IMAGE_REMOTE=r2:bucket/images`, and `BLOG_IMAGE_PUBLIC_BASE=https://your-image-host/path`. Set site `PUBLIC_IMAGE_BASE` to the corresponding HTTPS base when needed. Configure rclone credentials separately; do not put secrets in these values.
5. Run publisher dry-run, inspect errors and planned changes, then run live after owner approval. Verify deployed posts and image delivery.

## Build

- `npm run build`: build real content into `dist/`, including when there are no posts.
- `npm run build:fixtures`: build synthetic fixtures from `tests/fixtures/site/` into `dist-fixtures/` in an isolated temporary work directory; real posts remain untouched.
- `npm run dev`: run Astro locally. For background operation use `astro dev --background` and `astro dev stop`, `status`, or `logs`.

The GitHub Actions workflow deploys the `main` branch. Publisher tooling and its tests are maintained separately.

Publisher decisions use the same source snapshot for both languages:

| Source state | Published result |
| --- | --- |
| Korean explicitly `publish: false` or `publish: no`, case-insensitive; or Korean absent | Withdraw Korean and English, subject to removal guards |
| Korean present but invalid, including missing or misplaced footer, empty publish value, parsing, conversion or image error | Preserve previously published Korean and English; warn |
| Korean valid and `publish: true` | Publish or update Korean, subject to English errors |
| English explicitly `publish: false` or `publish: no`, case-insensitive; or English absent | Withdraw English; Korean follows its own state |
| English present but invalid, including missing or misplaced footer, empty publish value, parsing, conversion or image error | Preserve previously published pair unless Korean explicitly withdraws or is absent; warn |
| Academic source absent or explicitly `publish: false` or `publish: no`, case-insensitive | Withdraw academic post, subject to removal guards |
| Academic source present but invalid or missing a valid publish value | Preserve previously published post; warn |
| Academic source valid and `publish: true` | Publish or update at tracked destination |

For both sites, destination slugs come only from source filenames, after removing an optional date prefix. Files with no usable filename slug are rejected with a per-file error; if already tracked, their published versions remain at tracked paths with a warning. Rename such files to publish changes. Academic Ulysses sheets with embedded images are unsupported.

Never-published sheets without a valid footer remain unpublished. Academic removals stop when all tracked posts or more than two posts would be removed, unless `--allow-mass-removal` is set.

Tags are NFC-normalized, stripped, emptied tags dropped, and duplicates removed in first-seen order. Identical tags across posts are shared.
