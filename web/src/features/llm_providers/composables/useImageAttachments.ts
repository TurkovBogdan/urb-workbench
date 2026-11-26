/**
 * Pictures attached to a chat message before it is sent: a paste from the clipboard, a drop, a file
 * choice. Until sending they live in the browser (`URL.createObjectURL`); the limits are checked here,
 * before sending — a server refusal after it would cost the person a wait. The server checks them
 * once more: the screen is not the only one that can send a message.
 *
 * A drop reaches the chat through the window's file guard (`useFileDropZone`): the page registers
 * its conversation as a zone and hands the dropped files here. The refusal texts are the caller's
 * business (`onRefused`).
 */
import { ref, type Ref } from 'vue'

export interface ImageAttachment {
  id: number
  file: File
  url: string
}

export interface ImageAttachmentLimits {
  maxCount: number
  maxMb: number
}

export type ImageAttachmentRefusal =
  | { kind: 'not_image'; name: string }
  | { kind: 'too_many'; max: number }
  | { kind: 'too_big'; name: string; maxMb: number }

const BYTES_PER_MB = 1024 * 1024

let sequence = 0

export function useImageAttachments(options: {
  limits: Ref<ImageAttachmentLimits>
  /** Whether attaching is possible now (a chat is open, nothing is in flight). */
  enabled: () => boolean
  onRefused: (refusal: ImageAttachmentRefusal) => void
}) {
  const attachments = ref<ImageAttachment[]>([])

  function addFiles(files: Iterable<File>) {
    for (const file of files) {
      if (!file.type.startsWith('image/')) {
        options.onRefused({ kind: 'not_image', name: file.name })
        continue
      }
      if (attachments.value.length >= options.limits.value.maxCount) {
        options.onRefused({ kind: 'too_many', max: options.limits.value.maxCount })
        break
      }
      if (file.size > options.limits.value.maxMb * BYTES_PER_MB) {
        options.onRefused({ kind: 'too_big', name: file.name, maxMb: options.limits.value.maxMb })
        continue
      }
      sequence += 1
      attachments.value.push({ id: sequence, file, url: URL.createObjectURL(file) })
    }
  }

  function remove(id: number) {
    const gone = attachments.value.find(item => item.id === id)
    if (gone) URL.revokeObjectURL(gone.url)
    attachments.value = attachments.value.filter(item => item.id !== id)
  }

  function revoke(items: ImageAttachment[]) {
    items.forEach(item => URL.revokeObjectURL(item.url))
  }

  function clear() {
    revoke(attachments.value)
    attachments.value = []
  }

  /** Take the attached for sending; the attachment field empties, the addresses stay alive. */
  function take(): ImageAttachment[] {
    const taken = attachments.value
    attachments.value = []
    return taken
  }

  /** Put the unsent back — otherwise the attached would vanish along with the refusal. */
  function restore(items: ImageAttachment[]) {
    attachments.value = items
  }

  // A paste is caught on the whole conversation, not only in the field: a screenshot is pasted
  // without aiming at the textarea. Text from the clipboard goes its own way — only a clipboard with
  // pictures is intercepted.
  function onPaste(event: ClipboardEvent) {
    if (!options.enabled()) return
    const images = [...(event.clipboardData?.files ?? [])].filter(file => file.type.startsWith('image/'))
    if (images.length === 0) return
    event.preventDefault()
    addFiles(images)
  }

  /** `true` — the drop was taken. */
  function onDrop(event: DragEvent): boolean {
    if (!options.enabled()) return false
    const files = event.dataTransfer?.files
    if (!files || files.length === 0) return false
    addFiles(files)
    return true
  }

  return { attachments, addFiles, remove, revoke, clear, take, restore, onPaste, onDrop }
}
