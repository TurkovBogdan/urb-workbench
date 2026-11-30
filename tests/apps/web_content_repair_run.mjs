// Scenarios for the error repair page's piece runner, executed under Node against the real file —
// see `test_web_content_repair_run.py`. Run as `node … web_content_repair_run.mjs <scenario>`; a
// failed `assert` exits non-zero with the reason on stderr.
//
// The page leads a run piece by piece: the next piece only after the answer to the last, kind after
// kind; leaving the page stops the run after the piece in flight; a refusal ends it; and only the
// server's word says the run is finished.

import assert from 'node:assert/strict'

const WEB_SRC = new URL('../../web/src/', import.meta.url)

const RUNNER = new URL('features/content_repair/runner.ts', WEB_SRC)
const { createPieceRunner } = await import(RUNNER.href)

const settle = () => new Promise((resolve) => setTimeout(resolve, 0))

/** A server whose answers the scenario releases one by one; `calls` — every piece asked for. */
function server() {
  const calls = []
  const send = (kind, limit) =>
    new Promise((resolve, reject) => {
      calls.push({ kind, limit, resolve, reject })
    })
  return { send, calls }
}

const piece = (kind, extra = {}) => ({
  kind,
  processed: 1,
  fixed: 1,
  skipped: [],
  done: false,
  finished: false,
  ...extra,
})

const PLAN = [
  { kind: 'tasks.task', total: 3, piece_rows: 2 },
  { kind: 'tasks.note', total: 1, piece_rows: 50 },
]

const SCENARIOS = {
  async 'one-piece-at-a-time-kind-after-kind'() {
    const s = server()
    const runner = createPieceRunner(s.send, () => {})
    const ended = runner.run(PLAN)

    await settle()
    assert.deepEqual(s.calls.map((call) => [call.kind, call.limit]), [['tasks.task', 2]])
    s.calls[0].resolve(piece('tasks.task'))
    await settle()
    assert.deepEqual(s.calls.map((call) => call.kind), ['tasks.task', 'tasks.task'])
    s.calls[1].resolve(piece('tasks.task', { done: true }))
    await settle()
    assert.deepEqual(s.calls.map((call) => [call.kind, call.limit]).at(-1), ['tasks.note', 50])
    s.calls[2].resolve(piece('tasks.note', { done: true, finished: true }))

    assert.equal(await ended, 'finished')
    assert.equal(s.calls.length, 3)
  },

  async 'the-counters-grow-after-each-answer'() {
    const s = server()
    const seen = []
    const runner = createPieceRunner(s.send, (answer) => seen.push(answer.fixed))
    const ended = runner.run(PLAN)

    await settle()
    assert.deepEqual(seen, [])
    s.calls[0].resolve(piece('tasks.task', { fixed: 4 }))
    await settle()
    assert.deepEqual(seen, [4])
    s.calls[1].resolve(piece('tasks.task', { fixed: 2, done: true }))
    await settle()
    assert.deepEqual(seen, [4, 2])
    s.calls[2].resolve(piece('tasks.note', { fixed: 0, done: true, finished: true }))
    await ended
    assert.deepEqual(seen, [4, 2, 0])
  },

  async 'leaving-stops-after-the-piece-in-flight'() {
    const s = server()
    const seen = []
    const runner = createPieceRunner(s.send, (answer) => seen.push(answer.kind))
    const ended = runner.run(PLAN)

    await settle()
    runner.stop()
    s.calls[0].resolve(piece('tasks.task'))

    assert.equal(await ended, 'stopped')
    assert.equal(s.calls.length, 1)
    assert.deepEqual(seen, ['tasks.task'])
  },

  async 'a-stop-between-kinds-sends-no-more'() {
    const s = server()
    const runner = createPieceRunner(s.send, (answer) => {
      if (answer.done) runner.stop()
    })
    const ended = runner.run(PLAN)

    await settle()
    s.calls[0].resolve(piece('tasks.task', { done: true }))

    assert.equal(await ended, 'stopped')
    assert.deepEqual(s.calls.map((call) => call.kind), ['tasks.task'])
  },

  async 'a-refused-piece-ends-the-run'() {
    const s = server()
    const runner = createPieceRunner(s.send, () => {})
    const ended = runner.run(PLAN)

    await settle()
    s.calls[0].reject(new Error('content_repair.run.not_found'))

    await assert.rejects(ended, /run\.not_found/)
    await settle()
    assert.equal(s.calls.length, 1)
  },

  async 'only-the-server-says-finished'() {
    const s = server()
    const runner = createPieceRunner(s.send, () => {})
    const ended = runner.run(PLAN)

    await settle()
    s.calls[0].resolve(piece('tasks.task', { done: true }))
    await settle()
    s.calls[1].resolve(piece('tasks.note', { done: true }))

    assert.equal(await ended, 'stopped')
  },

  // The page left while the copy was being taken: the plan comes to a stopped runner.
  async 'a-stop-before-the-run-holds'() {
    const s = server()
    const runner = createPieceRunner(s.send, () => {})
    runner.stop()

    assert.equal(await runner.run(PLAN), 'stopped')
    await settle()
    assert.equal(s.calls.length, 0)
  },

  async 'a-stopped-runner-stays-stopped'() {
    const s = server()
    const runner = createPieceRunner(s.send, () => {})
    const first = runner.run(PLAN)

    await settle()
    runner.stop()
    s.calls[0].resolve(piece('tasks.task'))
    assert.equal(await first, 'stopped')
    assert.equal(await runner.run(PLAN), 'stopped')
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
