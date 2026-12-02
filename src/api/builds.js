import { apiRequest } from './client'
import { mapSavedBuildResponse, toSavedBuildPayload } from './mappers'

export const savedBuildsApi = {
  async list() {
    return (await apiRequest('/builds', { requiresAuth: true })).map(mapSavedBuildResponse)
  },
  async create(build, name) {
    return mapSavedBuildResponse(await apiRequest('/builds', { requiresAuth: true, method: 'POST', body: JSON.stringify(toSavedBuildPayload(build, name)) }))
  },
  async update(build, name = build.name) {
    return mapSavedBuildResponse(await apiRequest(`/builds/${build.id}`, { requiresAuth: true, method: 'PUT', body: JSON.stringify({ ...toSavedBuildPayload(build, name), revision: build.revision }) }))
  },
  async remove(id) {
    await apiRequest(`/builds/${id}`, { requiresAuth: true, method: 'DELETE' })
  },
  async import(deviceBuilds) {
    return apiRequest('/builds/import', { requiresAuth: true, method: 'POST', body: JSON.stringify({ builds: deviceBuilds }) })
  },
}
