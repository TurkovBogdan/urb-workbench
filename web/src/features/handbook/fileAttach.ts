// What a handbook page's text field does with a file pasted or dropped into it (`MarkdownEditor`'s
// `attach`): the file goes to the page and the field gets its code, `IMAGE@` for a picture, `FILE@`
// for the rest. A handbook itself holds no files, so its rules field gets no `attach`.
//
// The same bytes the page holds already are no failure here: the field gets the code of the file
// the page has.
//
// A file over the storage's ceiling is refused before it is sent (`pageFileRefuse`, the field's and
// the files card's `refuse`), in the words the server would refuse it with.
//
// What a picture of the page shown full screen is called is the page's to edit
// (`pageFileEditor`, lent to the media panel): a deleted page's files are only read.
import { ApiError } from '@/api/client/internal'
import { FILE_TOO_LARGE } from '@/api/upload'
import type { FileBindingEditor } from '@/components/files/fileBinding'
import type { AttachFile, RefuseFile } from '@/components/markdown/editor/behavior'
import { fileQuote } from '@/components/markdown/shared/contracts'
import { useStorageStore } from '@/stores/storage'

import { detachPageFile, updatePageFile, uploadPageFile } from './api'

const ALREADY_ATTACHED = 'handbook.file.already_attached'

export const pageFileRefuse: RefuseFile = (file) => useStorageStore().tooLarge(file, FILE_TOO_LARGE)

/** `page` — the page on screen, `null` while none is: then nothing is edited. */
export function pageFileEditor(page: () => string | null, readonly: () => boolean): FileBindingEditor {
  return {
    save: async (file, patch) => {
      const holder = page()
      if (holder) await updatePageFile(holder, file, patch)
    },
    remove: async (file) => {
      const holder = page()
      if (holder) await detachPageFile(holder, file)
    },
    readonly: () => !page() || readonly(),
  }
}

export function pageFileAttach(page: string): AttachFile {
  return async (file) => {
    try {
      const row = await uploadPageFile(page, file)
      return fileQuote(row.code, row.type)
    } catch (error) {
      if (error instanceof ApiError && error.code === ALREADY_ATTACHED && error.params?.file) {
        return fileQuote(String(error.params.file), String(error.params.type ?? ''))
      }
      throw error
    }
  }
}
