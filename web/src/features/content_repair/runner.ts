// The pieces of a run, sent by the page itself: kind after kind in the plan's order, the next piece
// only after the answer to the last — the server walks every kind by its own cursor and has no
// runner of its own. Leaving the page calls `stop`: the piece in flight plays out on the server,
// the next one is not sent.
//
// A runner leads one run, and a stop holds for good: the page makes the runner before it asks for
// the copy, so leaving while the copy is taken stops the run before its first piece. The next run
// gets a runner of its own.
//
// Kept apart from the page and from Vue so that its order — one piece at a time, a stop between
// pieces, a refusal ending the run — is checked under Node
// (`tests/apps/test_web_content_repair_run.py`).

import type { PieceResult, PlannedKind } from './api'

/** `finished` — the server walked every kind; `stopped` — the page stopped before that. */
export type RunEnd = 'finished' | 'stopped'

export interface PieceRunner {
  /** Send the plan's pieces; a refused piece rejects, and nothing more is sent. */
  run: (plan: PlannedKind[]) => Promise<RunEnd>
  /** Send no piece after the one in flight — for good, a later `run` included. */
  stop: () => void
}

export function createPieceRunner(
  send: (kind: string, limit: number) => Promise<PieceResult>,
  onPiece: (piece: PieceResult) => void,
): PieceRunner {
  let stopped = false

  async function run(plan: PlannedKind[]): Promise<RunEnd> {
    for (const kind of plan) {
      let done = false
      while (!done) {
        if (stopped) return 'stopped'
        const piece = await send(kind.kind, kind.piece_rows)
        onPiece(piece)
        // Only the server knows every kind is walked: a plan read to its end without its word is
        // not called finished.
        if (piece.finished) return 'finished'
        done = piece.done
      }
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
