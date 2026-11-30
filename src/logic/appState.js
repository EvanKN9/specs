export function catalogUseInBuilderActions(item) {
  return [
    { type: 'set-component', category: item.category, id: item.id },
    { type: 'navigate', page: 'manual' },
  ]
}

export function parseSavedBuilds(stored) {
  if (!stored) return []
  try {
    const parsed = JSON.parse(stored)
    if (!Array.isArray(parsed)) return []
    return parsed.filter((build) => build && typeof build === 'object' && !Array.isArray(build) && build.components && typeof build.components === 'object' && !Array.isArray(build.components))
  } catch {
    return []
  }
}
