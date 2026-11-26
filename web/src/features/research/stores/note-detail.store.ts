import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import { editNoteDescription, getNote, renameNote, type NoteDetail } from '../api'
import { matchesQuery, normalizeQuery } from '../search'

// A note's page: its kind, title, description and body.
export const useNoteDetailStore = defineStore('research-note-detail', () => {
  const note = ref<NoteDetail | null>(null)
  const loading = ref(false)
  const error = ref<unknown>(null)

  const deleted = computed(() => Boolean(note.value?.deleted_at))

  // As on an area: everything searched is on the client already.
  const search = ref('')
  const needle = computed(() => normalizeQuery(search.value))
  const searching = computed(() => needle.value.length > 0)

  const briefMatches = computed(() =>
    matchesQuery([note.value?.title, note.value?.description], needle.value),
  )
  const bodyMatches = computed(() => matchesQuery([note.value?.body], needle.value))

  const matchCount = computed(() => Number(briefMatches.value) + Number(bodyMatches.value))

  let current = ''

  async function load(code: string) {
    if (code !== current) search.value = ''
    current = code
    loading.value = true
    error.value = null
    try {
      const data = await getNote(code, { report: false })
      if (current !== code) return
      note.value = data
    } catch (e) {
      if (current !== code) return
      error.value = e
      note.value = null
    } finally {
      if (current === code) loading.value = false
    }
  }

  // A refused rename ends here: the client's toast has said it, and the edit stays open with the
  // typed text (a NEW title closes it).
  const renaming = ref(false)

  async function rename(title: string) {
    const code = note.value?.code
    if (!code) return
    renaming.value = true
    try {
      note.value = await renameNote(code, title)
    } catch {
      // See above.
    } finally {
      renaming.value = false
    }
  }

  const describing = ref(false)

  async function saveDescription(description: string): Promise<boolean> {
    const code = note.value?.code
    if (!code) return false
    describing.value = true
    try {
      note.value = await editNoteDescription(code, description)
      return true
    } catch {
      return false
    } finally {
      describing.value = false
    }
  }

  return {
    note, deleted, loading, error, renaming, describing,
    search, searching, briefMatches, bodyMatches, matchCount,
    load, rename, saveDescription,
  }
})
