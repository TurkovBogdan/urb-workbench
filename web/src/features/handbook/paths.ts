// The handbook section's addresses, in one place. Two entries in the sidebar — the materials (the
// canvas editor) and the available handbooks (every handbook and its mount) — so their prefixes
// must not nest: the sidebar lights an entry by prefix, and `/handbook` under `/handbook/…` would
// light both. `workbench/entities/handbook.py::HandbookPageOpener` builds the same materials
// address for `interface_open`.
export const HANDBOOK_MATERIALS = '/handbook/materials'
export const HANDBOOK_AVAILABLE = '/handbook/available'

/**
 * The materials editor opened on a handbook or a page — one address for both, they share HANDBOOK@.
 * The code goes in as it is, as the opener and a pill (`REF_PATH`) put it: an encoded `@` would be a
 * second address of the same page, `%40` in the address bar.
 */
export function handbookNodePath(code: string): string {
  return `${HANDBOOK_MATERIALS}/${code}`
}

/**
 * A record's virtual path as the person reads it: from the canvas root, with a leading slash —
 * `/python/test/factories`. The API keeps the path bare (`python/test`), as the agent passes it;
 * the slash is added only on screen, in every place a path is shown.
 */
export function displayPath(path: string): string {
  return path ? `/${path.replace(/^\/+/, '')}` : ''
}
