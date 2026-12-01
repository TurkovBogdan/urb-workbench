# References: codes as links

Any entity code written into a body is turned into a link to that entity's page: a source, an
area, a note, a search, a research, a group alike — and so is the code of any other entity of the
app. The link is a **pill that shows the code** with a glyph for its type. Hovering it opens a
card with the entity's title and description; a click opens its page.

## Write it plain

```
The censor moved from blocking the protocol to knocking out AS prefixes — RESEARCH_SOURCE@1A2B3C4D5E.
```

That is the whole syntax: the code as a tool returned it, in the running text. Punctuation
around it — a dash, parentheses, a full stop — does not get in the way, and neither does case.

**Where a code is NOT converted** — these leave dead text on the page:

- inside a fenced code block;
- inside a code span that holds anything besides the one code — `` `see RESEARCH_SOURCE@…` ``
  stays literal (a span holding just the code is still a link);
- inside the label of a markdown link — `[RESEARCH_SOURCE@…](…)` renders as literal text,
  because a link cannot nest inside a link;
- glued to more hex characters — a code is exactly ten of them after the `@`, and a longer run is
  not a code.

## The reader sees the code, not the title

A pill reads as a citation mark, not as words: the title shows only when the reader points at
it. So the sentence has to carry its meaning on its own, with the code where a reference goes.

- Good: `Лимит считается на IP-адрес, а не на аккаунт — RESEARCH_SOURCE@…`
- Good: `Подробный разбор лимитов — в отдельной области (RESEARCH_AREA@…).`
- Bad: `Как показывает RESEARCH_SOURCE@…, лимит…` — the reader gets a code where the sentence needs
  a name.

A dash before the code, a code in parentheses, or a code at the end of the sentence reads well.
A code standing in for a noun in the middle of a sentence does not.

## Cite honestly

- Cite only sources you read with `source_get` and kept with `source_review`. A filtered source
  or one still `pending` is not evidence.
- Never invent a code. Codes come back from `query_search_run`, `sources_list`, and the
  create tools — nowhere else. A code that names nothing shows as a red pill.
- Pass a code back exactly as you received it, prefix included.
- Cross-link siblings by code rather than by name: the link survives a rename, the name doesn't.

## Tables

A pill in a table cell is capped at about 30 characters, which a code fits, but the cell itself
is capped at about 60: a cell of several codes wraps into a tall, narrow column. Cite in prose;
keep tables for values.
