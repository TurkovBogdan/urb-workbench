// The addresses of a search run and of a page: the ones the backend builds for previews and
// `interface_open` (`search_path` and `page_path` in `web_search/lookup.py`) and the pills lead to
// (`REF_PATH`). The code goes in as it is — an encoded `@` would be a second address of the same
// page, `%40` in the address bar.
export function searchPath(code: string): string {
  return `/web-search/searches/${code}`
}

export function pagePath(code: string): string {
  return `/web-search/pages/${code}`
}
