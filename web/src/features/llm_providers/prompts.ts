// The system prompt rules shared by their screen and the chats — pure functions without Vue and
// runtime imports: they are checked by running them in Node (`tests/apps/test_web_llm_prompts.py`).

import type { PromptGroup, SystemPrompt } from './api'

/** The display order of groups and prompts, the same as the backend's (`ordering.py::display_key`):
 * a bigger `sort` higher, equal ones by the lower-cased title, then by id. Not `localeCompare`: the
 * backend cannot reproduce a locale's collation, and a tie broken differently on the two sides
 * sends a move named by its neighbour here to another place there. */
export function byDisplayOrder<T extends { sort: number; title: string; id: number }>(a: T, b: T): number {
  return b.sort - a.sort || compareText(a.title.toLowerCase(), b.title.toLowerCase()) || a.id - b.id
}

function compareText(a: string, b: string): number {
  return a < b ? -1 : a > b ? 1 : 0
}

/**
 * A number from an input field. An empty field is `fallback`, not 0: a cleared `VNumberInput`
 * gives `null`, and `Number(null)` is 0 — a prompt without a sort would drop to the very bottom. A
 * fraction is rounded: the backend takes only an integer.
 */
export function fieldNumber(value: unknown, fallback: number): number {
  if (value === null || value === undefined || (typeof value === 'string' && !value.trim())) return fallback
  const number = Number(value)
  return Number.isFinite(number) ? Math.round(number) : fallback
}

/** An item of the chat's prompt field: the title, under it the group and the code. */
export interface PromptChoice {
  title: string
  subtitle: string
  value: string
}

/**
 * The library's prompts for the choice field — in the order of the «System prompts» screen: the
 * groups by display order, inside a group the prompts by it too. A prompt of a group not in the
 * list goes last.
 */
export function promptChoices(groups: PromptGroup[], prompts: SystemPrompt[]): PromptChoice[] {
  const ordered = [...groups].sort(byDisplayOrder)
  const rank = new Map(ordered.map((group, index) => [group.id, index]))
  const title = new Map(groups.map(group => [group.id, group.title]))
  const rankOf = (prompt: SystemPrompt) => rank.get(prompt.group_id) ?? ordered.length
  return [...prompts]
    .sort((a, b) => rankOf(a) - rankOf(b) || byDisplayOrder(a, b))
    .map(prompt => ({
      title: prompt.title,
      subtitle: [title.get(prompt.group_id), prompt.code].filter(Boolean).join(' · '),
      value: prompt.code,
    }))
}
