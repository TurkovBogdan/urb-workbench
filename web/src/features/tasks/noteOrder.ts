// A task's notes with its bin among them, in the order the backend lists notes
// (`crud/note.py::_notes_in_order`): `sort` downward, then the earlier created, then the code.
//
// A restore keeps a note's `sort`, so a deleted note shown at its place here is where it comes
// back. The task's response carries the two lists apart — the rest of the page reads the live ones
// only — so the notes section puts them together itself.

/** What the order reads of a note; a `TaskNoteRow` has it. */
export interface PlacedNote {
  code: string
  sort: number
  created_at: string
}

/** The live and the deleted notes in one list, each at its place; either list may come in any order. */
export function notesInPlace<T extends PlacedNote>(live: readonly T[], deleted: readonly T[]): T[] {
  return [...live, ...deleted].sort(byPlace)
}

// `created_at` is `YYYY-MM-DD HH:MM:SS` in UTC, so its text order is its time order; the codes
// share their word, so theirs is the order of the bare codes the backend sorts.
function byPlace(a: PlacedNote, b: PlacedNote): number {
  if (a.sort !== b.sort) return b.sort - a.sort
  if (a.created_at !== b.created_at) return a.created_at < b.created_at ? -1 : 1
  if (a.code === b.code) return 0
  return a.code < b.code ? -1 : 1
}
