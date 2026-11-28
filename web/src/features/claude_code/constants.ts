// While a turn runs, the page rereads the events that came after the last one it holds.
export const EVENTS_POLL_MS = 800

export const TITLE_MAX = 256
export const MODEL_MAX = 128
export const SYSTEM_PROMPT_APPEND_MAX = 20000

// Suggestions for the model field; any alias or model id the CLI takes is accepted.
export const MODEL_SUGGESTIONS = ['opus', 'sonnet', 'haiku']
