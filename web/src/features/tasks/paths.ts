// The addresses of a task and of its note: the ones the backend builds for previews and
// `interface_open` (`task_page` in `tasks/lookup.py`) and a task's pill leads to (`REF_PATH`). The
// codes go in as they are — an encoded `@` would be a second address of the same page, `%40` in
// the address bar.
export function taskPath(code: string): string {
  return `/tasks/task/${code}`
}

/** A note opens inside its task's address: only the task knows whose note it is. */
export function taskNotePath(taskCode: string, noteCode: string): string {
  return `${taskPath(taskCode)}/note/${noteCode}`
}
