// Field limits of the system prompts — a mirror of `src/modules/llm_providers/constants.py`: the
// backend refuses past them, and the form does not let them be typed, so the refusal does not come
// after «Save».

export const PROMPT_TITLE_MAX = 128
export const PROMPT_DESCRIPTION_MAX = 512
export const PROMPT_CODE_MAX = 64
export const PROMPT_TEXT_MAX = 65536
/** Lower-case Latin, digits and `_ . -`, a letter or a digit first. */
export const PROMPT_CODE_PATTERN = /^[a-z0-9][a-z0-9_.-]*$/
/** A chat's title — the journal session's `TITLE_MAX`. */
export const CHAT_TITLE_MAX = 256
/** The middle of the scale: a bigger `sort` stands higher. */
export const SORT_DEFAULT = 500

/** Chat types — a mirror of `SESSION_TYPES`; `tests/apps/test_web_llm_chat_types.py` catches a drift. */
export const CHAT_TYPE_CHAT = 'chat'
export const CHAT_TYPES = [CHAT_TYPE_CHAT] as const
export type ChatType = (typeof CHAT_TYPES)[number]

/** The chat table's order — a mirror of `SESSION_SORTS`. */
export const CHAT_SORT_KEYS = ['last_activity_at', 'created_at', 'title'] as const
export type ChatSortKey = (typeof CHAT_SORT_KEYS)[number]

/** The bounds of a chat's model settings — the same as the module's: `TEMPERATURE_*`, `MAX_TOKENS_*`. */
export const TEMPERATURE_MIN = 0
export const TEMPERATURE_MAX = 2
export const TEMPERATURE_STEP = 0.05
export const MAX_TOKENS_MIN = 1
export const MAX_TOKENS_MAX = 200_000

/** A chat tool is `<server code>__<tool>`: a mirror of `TOOL_NAME_SEPARATOR`. */
export const TOOL_NAME_SEPARATOR = '__'
/** Why a turn with tools stopped short of a text answer — a mirror of `TURN_STOPS`. */
export const TURN_STOPPED_LIMIT = 'iteration_limit'
export const TURN_STOPS = [TURN_STOPPED_LIMIT] as const
/** While a turn runs, the page rereads the journal at this step: the calls show as they run. */
export const TURN_POLL_MS = 1500
