// Where a dragged page landed — one rule for every container of the handbook tree.
//
// The neighbour is not read from the markup after the drop: `vue-draggable-plus` reverts the DOM
// reorder so that Vue redoes it from its own list, and a neighbour read after the revert is a
// neighbour in the old order. The place is computed from the library's `newIndex` over the
// container's codes with the moved page itself left out — the same whether the revert happened or
// not, and for a move into another container, where the page is simply not there yet.
// (`features/tasks/drag.ts` holds the same rule for the task list.)

/**
 * Codes of the container's live pages in order; the moved one left out. Deleted pages shown in the
 * tree are skipped: the library's `newIndex` counts draggable items only, and the backend places a
 * page among live siblings only — a deleted one holds no place in the row.
 */
function neighbours(container: HTMLElement, movedCode: string): string[] {
  return [...container.children]
    .filter((child) => child.classList.contains('handbook-tree__item--page'))
    .map((child) => (child as HTMLElement).dataset?.code)
    .filter((code): code is string => !!code && code !== movedCode)
}

/** Code of the page the moved one landed BELOW; `null` — it became first. */
export function anchorAfterDrop(
  container: HTMLElement,
  movedCode: string,
  newIndex: number | undefined,
): string | null {
  // A handbook row (`HandbookDropZone`) has no places inside: the page goes to the END of the
  // handbook's top level, after the page the row names as last.
  if (container.dataset.drop === 'end') return container.dataset.after || null
  if (!newIndex) return null
  return neighbours(container, movedCode)[newIndex - 1] ?? null
}

/** A page left the tree's own place: where it now hangs and after which sibling. */
export interface PageDrop {
  code: string
  /** The handbook (its top level) or the page it now hangs under. */
  parent: string
  after: string | null
}
