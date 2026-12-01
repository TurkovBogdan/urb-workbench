// Scenarios for the order the notes section shows a task's notes in with its bin among them,
// executed under Node against the real file — see `test_web_note_order.py`. Run as
// `node … web_note_order.mjs <scenario>`; a failed `assert` exits non-zero with the reason on stderr.
//
// A deleted note is shown where a restore brings it back, so what is checked is that the merge
// follows the backend's order: `sort` downward, then the earlier created, then the code.

import assert from 'node:assert/strict'

const WEB_SRC = new URL('../../web/src/', import.meta.url)

const { notesInPlace } = await import(new URL('features/tasks/noteOrder.ts', WEB_SRC).href)

const note = (code, sort, createdAt = '2026-12-01 10:00:00') => ({ code, sort, created_at: createdAt })
const codes = (notes) => notes.map((one) => one.code)

const scenarios = {
  // The bin empty: the live notes as they came.
  no_bin: () => {
    const live = [note('A', 300), note('B', 200)]
    assert.deepEqual(codes(notesInPlace(live, [])), ['A', 'B'])
  },
  // A note deleted from the middle stands between its old neighbours.
  deleted_between_live: () => {
    assert.deepEqual(codes(notesInPlace([note('A', 300), note('C', 100)], [note('B', 200)])), ['A', 'B', 'C'])
  },
  // The live notes reordered meanwhile: the backend put the bin below them, and so does the page.
  bin_below_a_reorder: () => {
    const live = [note('C', 300), note('A', 200)]
    assert.deepEqual(codes(notesInPlace(live, [note('B', 100)])), ['C', 'A', 'B'])
  },
  // Neither list has to come sorted: the place is read from each note.
  any_input_order: () => {
    const live = [note('C', 100), note('A', 500)]
    const deleted = [note('D', 50), note('B', 300)]
    assert.deepEqual(codes(notesInPlace(live, deleted)), ['A', 'B', 'C', 'D'])
  },
  // An import may give two notes one `sort`: the earlier created goes first, then the lower code.
  ties_by_creation_then_code: () => {
    const live = [note('F1', 100, '2026-12-01 10:00:02'), note('0A', 100, '2026-12-01 10:00:01')]
    const deleted = [note('E9', 100, '2026-12-01 10:00:01')]
    assert.deepEqual(codes(notesInPlace(live, deleted)), ['0A', 'E9', 'F1'])
  },
  // The merge returns a new list: the task's own lists stay as the response gave them.
  inputs_untouched: () => {
    const live = [note('C', 100), note('A', 300)]
    const deleted = [note('B', 200)]
    notesInPlace(live, deleted)
    assert.deepEqual(codes(live), ['C', 'A'])
    assert.deepEqual(codes(deleted), ['B'])
  },
}

const [name] = process.argv.slice(2)
if (name === '--list') {
  console.log(JSON.stringify(Object.keys(scenarios)))
} else {
  const run = scenarios[name]
  if (!run) throw new Error(`unknown scenario: ${name}`)
  await run()
  console.log('ok')
}
