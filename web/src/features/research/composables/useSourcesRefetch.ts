// Fetching one source's material again — part of the "Sources" section.
//
// A composable, not a store: the action has no data of its own, it changes someone else's. After it
// the page reads its sources anew rather than patching the answer in: a page is shared between
// researches, and a revived page may have cleared the error from rows nobody asked about. The toast
// is the only trace of the action: a row still without material looks just as it did before the
// press, and silence would read as "nothing happened".
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'

import { pushToast } from '@/composables/useToasts'

import { refetchSourceDocument, type SourceDocumentRow } from '../api'

/** @param reload Read the section's sources again. */
export function useSourcesRefetch(reload: () => unknown) {
  const { t } = useI18n()

  // A code, not a flag: it tells which row is being fetched, and only that one is locked.
  const refetchingCode = ref<string | null>(null)

  // The outcome is the row's new status: `error` — still no material.
  function report(row: SourceDocumentRow) {
    if (row.status === 'error') pushToast(t('research.doc.refetch.failed'), 'warn')
    else pushToast(t('research.doc.refetch.done'), 'success')
  }

  async function refetchOneSource(code: string) {
    if (refetchingCode.value) return
    refetchingCode.value = code
    try {
      report(await refetchSourceDocument(code))
      await reload()
    } catch {
      // The client's toast has said it; what is left is to leave the section as it was.
    } finally {
      refetchingCode.value = null
    }
  }

  return { refetchingCode, refetchOneSource }
}
