import { onActivated, onDeactivated, watch } from 'vue'
import { useRoute } from 'vue-router'

/**
 * Loading a detail page by the code in its address — shared by the five pages of the frame.
 *
 * Two reasons to read again: the page was opened (`KeepAlive` keeps ONE instance per route, so a
 * return is an activation, not a mount), and the code in the address changed while the page is on
 * screen (from research to research by a link in a text).
 *
 * Both checks guard the watcher. The "on screen" flag: a cached page's watcher keeps running, and a
 * return to it with another code would load twice — by the watcher and by the activation. The
 * route NAME: every detail page names its parameter `code`, and by the time the leaving page's
 * watcher runs the address is already the next page's while its own deactivation has not come yet
 * — the cached area page would ask for an area by a note's code. The same holds for a reload the
 * change feed asks for in that window, so `reload` checks the name too.
 */
export function useDetailReload(load: (code: string) => void): { reload: () => void } {
  const route = useRoute()
  let ownRoute: string | undefined
  let active = false

  function reload(): void {
    const code = route.params.code
    if (String(route.name) === ownRoute && typeof code === 'string' && code) load(code)
  }

  onActivated(() => {
    active = true
    ownRoute = String(route.name)
    reload()
  })

  onDeactivated(() => { active = false })

  watch(() => route.params.code, () => {
    if (active) reload()
  })

  return { reload }
}
