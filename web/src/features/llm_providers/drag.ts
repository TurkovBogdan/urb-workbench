// Where a dragged prompt row landed — one rule for every container of the screen.
//
// By the time of `onEnd` the markup is no longer what it was at the drop: `vue-draggable-plus`
// keeps the order in its own array and ROLLS BACK the move in the DOM so that Vue makes it next. A
// neighbour read from the markup is a neighbour by the old order. So the position is computed from
// the library's `newIndex` and from the ids of the container's rows, the moved one excluded.

/** The ids of the container's rows in their order; the moved one excluded. */
function neighbours(container: HTMLElement, movedId: number): number[] {
  return [...container.children]
    .map((child) => Number((child as HTMLElement).dataset?.id))
    .filter((id) => Number.isInteger(id) && id > 0 && id !== movedId)
}

/**
 * The id of the prompt the moved one went UNDER; `null` — it became first.
 *
 * A card's header (`PromptGroupDropZone`, `data-drop="end"`) has no places inside: the prompt goes
 * to the END of the group's row — under the one the header names as the last.
 */
export function anchorAfterDrop(
  container: HTMLElement,
  movedId: number,
  newIndex: number | undefined,
): number | null {
  if (container.dataset.drop === 'end') {
    const last = Number(container.dataset.after) || null
    return last === movedId ? null : last
  }
  if (!newIndex) return null
  return neighbours(container, movedId)[newIndex - 1] ?? null
}
