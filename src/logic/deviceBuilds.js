const DEVICE_BUILDS_KEY = 'specs-saved-builds'
const UI_CATEGORIES = new Set(['cpu', 'gpu', 'motherboard', 'memory', 'storage', 'psu', 'case', 'cooler'])

function validBuild(value) {
  return value && typeof value === 'object' && typeof value.id === 'string' && value.id && typeof value.name === 'string' && value.name.trim() && value.components && typeof value.components === 'object' && !Array.isArray(value.components) && Object.entries(value.components).every(([category, id]) => UI_CATEGORIES.has(category) && typeof id === 'string' && id)
}

export function readDeviceBuilds(storage = window.localStorage) {
  try {
    const parsed = JSON.parse(storage.getItem(DEVICE_BUILDS_KEY) || '[]')
    return Array.isArray(parsed) ? parsed.filter(validBuild) : []
  } catch {
    return []
  }
}

export function toImportBuild(build) {
  return {
    client_id: build.id,
    name: build.name.trim(),
    components: Object.fromEntries(Object.entries(build.components).map(([category, id]) => [category === 'cooler' ? 'cpu_cooler' : category, id])),
  }
}

export function removeImportedDeviceBuilds(importedIndexes, storage = window.localStorage) {
  const builds = readDeviceBuilds(storage)
  const importedIds = new Set(importedIndexes.map((index) => builds[index]?.id).filter(Boolean))
  storage.setItem(DEVICE_BUILDS_KEY, JSON.stringify(builds.filter((build) => !importedIds.has(build.id))))
}

export function importDismissalKey(userId) {
  return `specs-import-dismissed:${userId}`
}
