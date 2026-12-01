// The field limits of a handbook and its pages mirror the DB columns (`handbook/constants.py`): the
// field itself stops overtyping instead of the backend refusing what was already typed.
export const HANDBOOK_SEGMENT_MAX = 64
export const HANDBOOK_TITLE_MAX = 128
export const HANDBOOK_DESCRIPTION_MAX = 512
export const HANDBOOK_BODY_MAX = 65536

/** The path segment rule of `handbook/rules.py`: a-z, 0-9, '_' and '-' (the set of the app's shared
 *  validator — `shared/utils/validators.ts`), starting with a letter or digit. */
export const HANDBOOK_SEGMENT_PATTERN = /^[a-z0-9][a-z0-9_-]*$/

/** The tree is at most four levels: handbook / page / page / page
 *  (`handbook/rules.py::DEPTH_MAX`). */
export const HANDBOOK_DEPTH_MAX = 4

/** The bounds of the navigation width the person drags (`core_interface/registry.py`). */
export const HANDBOOK_NAV_WIDTH_MIN = 200
export const HANDBOOK_NAV_WIDTH_MAX = 640
