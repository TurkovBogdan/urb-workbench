---
name: body-markup
description: Read before you write or edit a body (research / area / note) — how codes become links, which markdown this app renders, and how to shape a section.
---

# Writing a body

A body is the deliverable. It is rendered in the user's app, not read as raw text, so what you
type either becomes a page a person can navigate or a page that quietly mangles your work.

Three things decide that, and each has a section here:

- `references` — codes turn into clickable pills that lead to the entity's page. This is the
  single most valuable feature of a body: it is how the reader gets from a claim to its evidence.
  Read this one before your first body.
- `markdown` — what the renderer supports and what it silently drops. Read it before using
  anything beyond headings, paragraphs and lists — tables, code fences, images, raw HTML.
- `structure` — how to shape a body so it reads: what goes first, how headings drive the page
  outline, where explanations belong, and how to keep it editable with `body_add` /
  `body_replace` / `body_set_section`.

Read a section with `skill_get('body-markup', section='references')`.

## The short version

If you read nothing else:

1. Write a code plain in the running text — `RESEARCH_SOURCE@…`, `RESEARCH_AREA@…`. It renders as
   a pill that shows the code; the entity's title appears only when the reader hovers it, so let
   the sentence say in words what it claims and put the code where the citation goes.
2. Cite with codes you actually reviewed and kept. Never invent one — a code that names nothing
   shows as a red pill.
3. Separate paragraphs with a blank line — a single newline is not a line break here.
4. Images do not render in a body, and raw HTML shows as literal text. Don't reach for either.
5. Lead with the answer, then the evidence. The user reads the top of the page first.
