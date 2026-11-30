// Scenarios for the migration page's piece runner, executed under Node against the real file — see
// `test_web_data_migration_run.py`. Run as `node … web_data_migration_run.mjs <scenario>`; a failed
// `assert` exits non-zero with the reason on stderr.
//
// The page leads an import piece by piece: the next piece only after the answer to the last, until
// the server says the import is over; leaving the page stops it after the piece in flight; a
// refusal ends it; and only the server's word says it is finished.

import assert from 'node:assert/strict'

const WEB_SRC = new URL('../../web/src/', import.meta.url)

const RUNNER = new URL('features/data_migration/runner.ts', WEB_SRC)
const { createPieceRunner } = await import(RUNNER.href)

const settle = () => new Promise((resolve) => setTimeout(resolve, 0))

/** A server whose answers the scenario releases one by one; `calls` — every piece asked for. */
function server() {
  const calls = []
  const send = () =>
    new Promise((resolve, reject) => {
      calls.push({ resolve, reject })
    })
  return { send, calls }
}

const piece = (table, extra = {}) => ({
  table,
  processed: 2,
  added: 1,
  skipped: 1,
  missing: 0,
  done: false,
  finished: false,
  ...extra,
})

const SCENARIOS = {
  async 'one-piece-at-a-time-until-the-server-says-finished'() {
    const s = server()
    const runner = createPieceRunner(s.send, () => {})
    const ended = runner.run()

    await settle()
    assert.equal(s.calls.length, 1)
    s.calls[0].resolve(piece('web_search_page'))
    await settle()
    assert.equal(s.calls.length, 2)
    s.calls[1].resolve(piece('web_search_page', { done: true }))
    await settle()
    assert.equal(s.calls.length, 3)
    s.calls[2].resolve(piece('research_source_document', { done: true, finished: true }))

    assert.equal(await ended, 'finished')
    assert.equal(s.calls.length, 3)
  },

  async 'the-counters-grow-after-each-answer'() {
    const s = server()
    const seen = []
    const runner = createPieceRunner(s.send, (answer) => seen.push([answer.table, answer.added]))
    const ended = runner.run()

    await settle()
    assert.deepEqual(seen, [])
    s.calls[0].resolve(piece('web_search_page', { added: 4 }))
    await settle()
    assert.deepEqual(seen, [['web_search_page', 4]])
    s.calls[1].resolve(piece('research_group', { added: 0, done: true, finished: true }))
    await ended
    assert.deepEqual(seen, [
      ['web_search_page', 4],
      ['research_group', 0],
    ])
  },

  async 'leaving-stops-after-the-piece-in-flight'() {
    const s = server()
    const seen = []
    const runner = createPieceRunner(s.send, (answer) => seen.push(answer.table))
    const ended = runner.run()

    await settle()
    runner.stop()
    s.calls[0].resolve(piece('web_search_page'))

    assert.equal(await ended, 'stopped')
    assert.equal(s.calls.length, 1)
    assert.deepEqual(seen, ['web_search_page'])
  },

  async 'a-done-table-is-no-end-of-the-import'() {
    const s = server()
    const runner = createPieceRunner(s.send, () => {})
    const ended = runner.run()

    await settle()
    s.calls[0].resolve(piece('web_search_page', { done: true }))
    await settle()
    assert.equal(s.calls.length, 2)
    runner.stop()
    s.calls[1].resolve(piece('web_search_query'))

    assert.equal(await ended, 'stopped')
  },

  async 'a-refused-piece-ends-the-run'() {
    const s = server()
    const runner = createPieceRunner(s.send, () => {})
    const ended = runner.run()

    await settle()
    s.calls[0].reject(new Error('data_migration.run.not_found'))

    await assert.rejects(ended, /run\.not_found/)
    await settle()
    assert.equal(s.calls.length, 1)
  },

  // The page left while the archive was checked and the copy taken: the plan comes to a stopped
  // runner.
  async 'a-stop-before-the-run-holds'() {
    const s = server()
    const runner = createPieceRunner(s.send, () => {})
    runner.stop()

    assert.equal(await runner.run(), 'stopped')
    await settle()
    assert.equal(s.calls.length, 0)
  },

  async 'a-stopped-runner-stays-stopped'() {
    const s = server()
    const runner = createPieceRunner(s.send, () => {})
    const first = runner.run()

    await settle()
    runner.stop()
    s.calls[0].resolve(piece('web_search_page'))
    assert.equal(await first, 'stopped')
    assert.equal(await runner.run(), 'stopped')
    assert.equal(s.calls.length, 1)
  },
}

const [scenario] = process.argv.slice(2)
if (scenario === '--list') {
  console.log(JSON.stringify(Object.keys(SCENARIOS)))
} else {
  await SCENARIOS[scenario]()
  console.log('ok')
}
