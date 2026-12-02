import { describe, expect, it } from 'vitest'
import { importDismissalKey, readDeviceBuilds, removeImportedDeviceBuilds, toImportBuild } from './deviceBuilds'

function storageWith(value) {
  let stored = value
  return {
    getItem: () => stored,
    setItem: (_key, next) => { stored = next },
    value: () => stored,
  }
}

describe('device saved-build migration', () => {
  it('ignores malformed local storage safely', () => {
    expect(readDeviceBuilds(storageWith('{bad json'))).toEqual([])
  })

  it('maps a valid cooler selection to the backend category and removes only imports that succeeded', () => {
    const builds = [
      { id: 'device-a', name: 'First', components: { cpu: 'cpu-id', cooler: 'cooler-id' } },
      { id: 'device-b', name: 'Second', components: { gpu: 'gpu-id' } },
    ]
    const storage = storageWith(JSON.stringify(builds))

    expect(toImportBuild(builds[0])).toEqual({ client_id: 'device-a', name: 'First', components: { cpu: 'cpu-id', cpu_cooler: 'cooler-id' } })
    removeImportedDeviceBuilds([0], storage)

    expect(JSON.parse(storage.value())).toEqual([builds[1]])
    expect(importDismissalKey('user-id')).toBe('specs-import-dismissed:user-id')
  })
})
