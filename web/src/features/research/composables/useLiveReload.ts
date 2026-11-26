import { useChangeSubscription } from '@/composables/useChangeSubscription'
import type { Change } from '@/stores/changes'

type Codes = () => (string | null | undefined)[]

export interface LiveCodes {
  /** The page's entity and what lies under it: a change naming one of them in `ids` or in `refs`
      (a new area names its research there, a source its query) is the page's. */
  own: Codes
  /** What the page shows of its parents — a title over its name: only their own change matters. A
      parent in `refs` is a sibling's change (another area of the same research). */
  parents: Codes
}

/**
 * A page re-reads itself when the agent writes what it shows — through the change feed.
 *
 * A bulk change names nothing and is taken. So is a new entity that names no parent: whose child it
 * is cannot be told, and a page missing it would be worse than one read in vain.
 *
 * The page loads itself on activation, so a return covers what it missed while hidden.
 */
export function useLiveReload(entities: string[], codes: LiveCodes, reload: () => unknown): void {
  function concerns(change: Change): boolean {
    if (!change.ids.length) return true
    const own = new Set(codes.own().filter(Boolean))
    const parents = new Set(codes.parents().filter(Boolean))
    if (change.ids.some((code) => own.has(code) || parents.has(code))) return true
    if (change.refs.some((code) => own.has(code))) return true
    return change.event === 'created' && !change.refs.length
  }

  useChangeSubscription({
    entities,
    match: concerns,
    onChange: () => { void reload() },
    onResync: () => { void reload() },
    reloadsOnReturn: true,
  })
}
