import assert from 'node:assert/strict'
import test from 'node:test'
import { catalogUseInBuilderActions, parseSavedBuilds } from './appState.js'

test('catalog use-in-builder selects the item before navigating to the manual builder', () => {
  assert.deepEqual(catalogUseInBuilderActions({ id: 'gpu02', category: 'gpu' }), [
    { type: 'set-component', category: 'gpu', id: 'gpu02' },
    { type: 'navigate', page: 'manual' },
  ])
})

test('malformed saved-build JSON hydrates as an empty list', () => {
  assert.deepEqual(parseSavedBuilds('{not-json'), [])
})

test('unexpected saved-build data hydrates as an empty list without touching other storage', () => {
  assert.deepEqual(parseSavedBuilds(JSON.stringify({ builds: [] })), [])
  assert.deepEqual(parseSavedBuilds(JSON.stringify([null, { id: 'valid', name: 'Build', components: { gpu: 'gpu01' } }])), [
    { id: 'valid', name: 'Build', components: { gpu: 'gpu01' } },
  ])
})
