// The pieces of an import, sent by the page itself: the next piece only after the answer to the
// last, until the server says the import is over. The server picks each piece's table — the
// tables go in the order of their dependencies — so the page only asks for the next one. Leaving
// the page calls `stop`: the piece in flight plays out on the server, the next one is not sent.
//
// A runner leads one run, and a stop holds for good: the page makes the runner before it asks for
// the check and the copy, so leaving while they are taken stops the run before its first piece.
// The next run gets a runner of its own.
//
// Kept apart from the page and from Vue so that its order — one piece at a time, a stop between
// pieces, a refusal ending the run — is checked under Node
// (`tests/apps/test_web_data_migration_run.py`).

import type { PieceResult } from './api'

/** `finished` — the server walked every table; `stopped` — the page stopped before that. */
export type RunEnd = 'finished' | 'stopped'

export interface PieceRunner {
  /** Send the pieces until the server says the import is over; a refused piece rejects. */
  run: () => Promise<RunEnd>
  /** Send no piece after the one in flight — for good, a later `run` included. */
  stop: () => void
}

export function createPieceRunner(
  send: () => Promise<PieceResult>,
  onPiece: (piece: PieceResult) => void,
): PieceRunner {
  let stopped = false

  async function run(): Promise<RunEnd> {
    while (!stopped) {
      const piece = await send()
      onPiece(piece)
      if (piece.finished) return 'finished'
    }
    return 'stopped'
  }

  return {
    run,
    stop: () => {
      stopped = true
    },
  }
}
