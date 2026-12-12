import { computed, onActivated, onDeactivated, onScopeDispose, ref, shallowRef, toValue, watch, type MaybeRefOrGetter } from 'vue'

// A page that names its own subject — a task by its title rather than by the word "Task" — tells
// the router guard here; the guard puts it in front of the app name and falls back to the route's
// `meta.title` while no page speaks.
//
// Only the page on screen speaks. Routed pages live in the global `KeepAlive`: a page that was left
// stays mounted, and its record updating in the background would retitle the tab of the page in
// front. A page releases only its own title: the page that leaves must not erase the title of the
// one that came, whatever order their hooks run in.
interface PageTitleClaim {
  owner: symbol
  text: string
}

const claim = shallowRef<PageTitleClaim | null>(null)

export const pageTitle = computed(() => claim.value?.text ?? null)

/**
 * Name the tab after this page's subject; call it in the routed page's own setup. An empty value —
 * the record not loaded yet, or the previous one still in the store — leaves the route's title.
 */
export function usePageTitle(title: MaybeRefOrGetter<string | null | undefined>): void {
  const owner = Symbol('page-title')
  // The page's own KeepAlive hooks, not the page frame's flag (`usePageActive`): the pages of a
  // shared frame (`DetailShell`) swap under it while the frame itself stays on screen.
  const onScreen = ref(true)
  onActivated(() => { onScreen.value = true })
  onDeactivated(() => { onScreen.value = false })

  function release(): void {
    if (claim.value?.owner === owner) claim.value = null
  }

  watch(
    () => (onScreen.value ? toValue(title)?.trim() : '') || null,
    (text) => {
      if (text) claim.value = { owner, text }
      else release()
    },
    { immediate: true },
  )

  onScopeDispose(release)
}
