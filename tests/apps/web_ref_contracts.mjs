// Scenarios for the entity-code contract both markdown zones share
// (`web/src/components/markdown/shared/contracts.ts`), executed under Node against the real file —
// see `test_web_ref_contracts.py`. Run as `node … web_ref_contracts.mjs <scenario>`.

import assert from 'node:assert/strict'

const contracts = await import(new URL('../../web/src/components/markdown/shared/contracts.ts', import.meta.url).href)
const { REF_TYPES, REF_CODE, WHOLE_CODE_SPAN, canonicalCode, parseRefCode, refIsFile, refIsMissing, refPath } = contracts

const HASH = '0123456789'

/** Every code the scanner finds in a text, as `[type, hash]`. */
function scan(text) {
  REF_CODE.lastIndex = 0
  return [...text.matchAll(REF_CODE)].map((match) => [match[1].toUpperCase(), match[2]])
}

/** A feature's module, imported by the scenario that reads it: one gone fails that scenario alone. */
function feature(path) {
  return import(new URL(`../../web/src/features/${path}`, import.meta.url).href)
}

const scenarios = {
  every_backend_type_is_in_the_vocabulary() {
    assert.deepEqual(
      [...REF_TYPES].sort(),
      [
        'FILE', 'HANDBOOK', 'IMAGE', 'RESEARCH', 'RESEARCH_AREA', 'RESEARCH_GROUP', 'RESEARCH_NOTE',
        'RESEARCH_QUERY', 'RESEARCH_SOURCE', 'TASK', 'TASK_GROUP', 'TASK_JOURNAL', 'TASK_NOTE',
        'TASK_STAGE', 'WEB_PAGE',
        'WEB_SEARCH', 'WORKSPACE',
      ],
    )
  },

  each_type_is_read_as_itself() {
    for (const type of REF_TYPES) {
      assert.deepEqual(scan(`see ${type}@${HASH}.`), [[type, HASH]], type)
    }
  },

  // A part of a task carries the task's word in front of its own: read whole, not as a task.
  a_part_of_a_task_is_not_a_task() {
    for (const type of ['TASK_GROUP', 'TASK_STAGE', 'TASK_JOURNAL', 'TASK_NOTE']) {
      assert.deepEqual(scan(`${type}@${HASH}`), [[type, HASH]], type)
    }
  },

  // The research words start with one another: a group and a note of a research are neither a
  // research nor a task's note.
  a_research_group_or_note_is_not_a_research() {
    assert.deepEqual(scan(`RESEARCH_GROUP@${HASH}`), [['RESEARCH_GROUP', HASH]])
    assert.deepEqual(scan(`RESEARCH_NOTE@${HASH}`), [['RESEARCH_NOTE', HASH]])
  },

  // The words a research's parts had before they took `RESEARCH_` name nothing now: an old body
  // draws them as text, not as a pill leading to the row its hash still names, and no tail of them
  // is a word of the vocabulary.
  a_retired_word_of_research_is_plain_text() {
    for (const word of ['RESEARCHGROUP', 'AREA', 'RESEARCHNOTE', 'QUERY', 'SOURCE']) {
      assert.deepEqual(scan(`см. ${word}@${HASH}, ${word.toLowerCase()}@${HASH}`), [], word)
      assert.equal(parseRefCode(`${word}@${HASH}`), null, word)
    }
  },

  several_codes_in_one_text_are_all_found() {
    assert.deepEqual(scan(`TASK@${HASH}, TASK_STAGE@${HASH} и HANDBOOK@${HASH}`), [
      ['TASK', HASH],
      ['TASK_STAGE', HASH],
      ['HANDBOOK', HASH],
    ])
  },

  a_lower_case_code_still_resolves_and_folds_to_upper() {
    assert.deepEqual(scan(`task@abcdef0123`), [['TASK', 'abcdef0123']])
    assert.equal(parseRefCode('  task@abcdef0123 '), 'TASK@ABCDEF0123')
    assert.equal(canonicalCode('task_note@abcdef0123'), 'TASK_NOTE@ABCDEF0123')
  },

  a_longer_or_shorter_hash_is_plain_text() {
    assert.deepEqual(scan(`TASK@${HASH}a`), [], 'eleven hex characters')
    assert.deepEqual(scan(`TASK@012345678`), [], 'nine hex characters')
    assert.equal(parseRefCode(`TASK@${HASH}a`), null)
  },

  an_unknown_type_is_plain_text() {
    assert.deepEqual(scan(`SHELF@${HASH} BOOK@${HASH}`), [])
    assert.equal(parseRefCode(`SHELF@${HASH}`), null)
  },

  // The retired words of a task's parts and of a web search name nothing, here as on the backend:
  // a body draws them as text, and no tail of them is a word of the vocabulary.
  a_retired_word_is_plain_text() {
    for (const word of ['TASKGROUP', 'GROUP', 'STAGE', 'JOURNAL', 'NOTE', 'SEARCH', 'PAGE']) {
      assert.deepEqual(scan(`см. ${word}@${HASH}, ${word.toLowerCase()}@${HASH}`), [], word)
      assert.equal(parseRefCode(`${word}@${HASH}`), null, word)
    }
  },

  // Bodies written before the handbook took its new word still quote `CODEX@`: no type reads it any
  // more, neither whole nor by its tail, so it stays text, as a retired `GROUP@` does.
  a_retired_word_of_the_handbook_is_plain_text() {
    assert.deepEqual(scan(`CODEX@${HASH} codex@abcdef0123`), [])
    assert.equal(parseRefCode(`CODEX@${HASH}`), null)
  },

  // A word of a system and its entity, joined by an underscore, is one type in either case.
  a_word_joined_by_an_underscore_is_one_type() {
    assert.deepEqual(scan(`web_page@${HASH} WEB_SEARCH@${HASH}`), [
      ['WEB_PAGE', HASH],
      ['WEB_SEARCH', HASH],
    ])
    assert.equal(parseRefCode(` web_search@abcdef0123 `), 'WEB_SEARCH@ABCDEF0123')
  },

  // Pinned, not desired: the scanner has no left word boundary, so a code glued to a longer word
  // still becomes a pill of the word's tail. Flips when a boundary is added to REF_CODE.
  a_code_glued_to_a_word_is_read_from_its_tail() {
    assert.deepEqual(scan(`SUBTASK@${HASH}`), [['TASK', HASH]])
  },

  // The leftmost match wins, so a word of the vocabulary is read whole rather than by its tail: a
  // research code, once a red `SEARCH` pill of its tail, is a research.
  a_word_of_the_vocabulary_is_read_whole() {
    assert.deepEqual(scan(`RESEARCH@${HASH}`), [['RESEARCH', HASH]])
  },

  a_whole_span_is_exactly_one_code() {
    assert.ok(WHOLE_CODE_SPAN.test(`TASK_STAGE@${HASH}`))
    assert.ok(!WHOLE_CODE_SPAN.test(`TASK_STAGE@${HASH} и`))
    assert.ok(!WHOLE_CODE_SPAN.test(`TASK@${HASH} TASK@${HASH}`))
  },

  the_address_the_code_alone_can_tell() {
    assert.equal(refPath(`TASK@${HASH}`), `/tasks/task/TASK@${HASH}`)
    assert.equal(refPath(`TASK_GROUP@${HASH}`), '/tasks/groups')
    assert.equal(refPath(`WORKSPACE@${HASH}`), '/workspaces')
    assert.equal(refPath(`HANDBOOK@${HASH}`), `/handbook/materials/HANDBOOK@${HASH}`)
    assert.equal(refPath(`WEB_SEARCH@${HASH}`), `/web-search/searches/WEB_SEARCH@${HASH}`)
    assert.equal(refPath(`WEB_PAGE@${HASH}`), `/web-search/pages/WEB_PAGE@${HASH}`)
    assert.equal(refPath(`RESEARCH_GROUP@${HASH}`), `/research/researches/RESEARCH_GROUP@${HASH}`)
    assert.equal(refPath(`RESEARCH@${HASH}`), `/research/researches/RESEARCH@${HASH}`)
    assert.equal(refPath(`RESEARCH_AREA@${HASH}`), `/research/areas/RESEARCH_AREA@${HASH}`)
    assert.equal(refPath(`RESEARCH_NOTE@${HASH}`), `/research/notes/RESEARCH_NOTE@${HASH}`)
    assert.equal(refPath(`RESEARCH_QUERY@${HASH}`), `/research/queries/RESEARCH_QUERY@${HASH}`)
    assert.equal(refPath(`RESEARCH_SOURCE@${HASH}`), `/research/sources/RESEARCH_SOURCE@${HASH}`)
    for (const type of ['TASK_STAGE', 'TASK_JOURNAL', 'TASK_NOTE', 'FILE', 'IMAGE']) {
      assert.equal(refPath(`${type}@${HASH}`), null, `${type} waits for its preview`)
    }
  },

  // A list and a pill open one page under one address: an encoded `@` would be a second one, with
  // `%40` in the address bar. A task's note is led to by its preview, which the backend builds.
  async a_list_leads_where_a_pill_leads() {
    const { taskPath, taskNotePath } = await feature('tasks/paths.ts')
    const { handbookNodePath } = await feature('handbook/paths.ts')
    const { searchPath, pagePath } = await feature('web_search/paths.ts')

    assert.equal(taskPath(`TASK@${HASH}`), refPath(`TASK@${HASH}`))
    assert.equal(handbookNodePath(`HANDBOOK@${HASH}`), refPath(`HANDBOOK@${HASH}`))
    assert.equal(searchPath(`WEB_SEARCH@${HASH}`), refPath(`WEB_SEARCH@${HASH}`))
    assert.equal(pagePath(`WEB_PAGE@${HASH}`), refPath(`WEB_PAGE@${HASH}`))
    assert.equal(
      taskNotePath(`TASK@${HASH}`, `TASK_NOTE@${HASH}`),
      `/tasks/task/TASK@${HASH}/note/TASK_NOTE@${HASH}`,
    )
  },

  only_a_file_opens_outside_the_app() {
    assert.ok(refIsFile(`FILE@${HASH}`))
    assert.ok(refIsFile(`IMAGE@${HASH}`))
    assert.ok(refIsFile(`image@${HASH}`), 'a lower-case prefix is still a file')
    for (const type of REF_TYPES.filter((type) => type !== 'FILE' && type !== 'IMAGE')) {
      assert.ok(!refIsFile(`${type}@${HASH}`), type)
    }
  },

  a_file_gone_from_the_storage_is_red_but_only_not_found_of_the_rest() {
    for (const miss of ['not_found', 'deleted']) {
      assert.ok(refIsMissing(`FILE@${HASH}`, miss), `FILE ${miss}`)
      assert.ok(refIsMissing(`IMAGE@${HASH}`, miss), `IMAGE ${miss}`)
    }
    // A file is shown wherever it was brought in; the workspace is not a verdict about it.
    assert.ok(!refIsMissing(`FILE@${HASH}`, 'foreign_scope'), 'FILE foreign_scope')
    assert.ok(!refIsMissing(`FILE@${HASH}`, 'failed'), 'a failed request is not a verdict')
    assert.ok(!refIsMissing(`FILE@${HASH}`, undefined), 'found or pending')
    assert.ok(refIsMissing(`TASK@${HASH}`, 'not_found'))
    assert.ok(!refIsMissing(`TASK@${HASH}`, 'deleted'))
    assert.ok(!refIsMissing(`HANDBOOK@${HASH}`, 'foreign_scope'))
  },
}

const name = process.argv[2]
if (name === '--list') {
  console.log(JSON.stringify(Object.keys(scenarios)))
} else {
  assert.ok(name in scenarios, `unknown scenario ${name}`)
  await scenarios[name]()
  console.log('ok')
}
