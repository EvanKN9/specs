import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const auth = vi.hoisted(() => ({ signOut: vi.fn(), user: { id: 'user-a', email: 'person@example.test' } }))
const api = vi.hoisted(() => ({
  checkCompatibility: vi.fn(),
  listAllComponents: vi.fn(),
  listComponents: vi.fn(),
  recommend: vi.fn(),
}))
const savedBuildsApi = vi.hoisted(() => ({
  create: vi.fn(),
  import: vi.fn(),
  list: vi.fn(),
  remove: vi.fn(),
  update: vi.fn(),
}))

vi.mock('./auth/context', () => ({ useAuth: () => auth }))
vi.mock('./api/client', () => ({ api }))
vi.mock('./api/builds', () => ({ savedBuildsApi }))

import App from './App'

beforeEach(() => {
  auth.signOut.mockReset()
  api.checkCompatibility.mockReset()
  api.listAllComponents.mockReset()
  api.listComponents.mockReset()
  api.recommend.mockReset()
  savedBuildsApi.create.mockReset()
  savedBuildsApi.import.mockReset()
  savedBuildsApi.list.mockReset()
  savedBuildsApi.remove.mockReset()
  savedBuildsApi.update.mockReset()
  api.checkCompatibility.mockResolvedValue({ rules: [] })
  api.listAllComponents.mockResolvedValue({ items: [] })
  savedBuildsApi.list.mockResolvedValue([])
  window.matchMedia = vi.fn().mockReturnValue({ matches: false })
})

describe('authenticated application shell', () => {
  it('shows the account control and keeps the signed-in home reachable from the SPECS logo', async () => {
    render(<App />)

    expect(screen.getByText('person@example.test')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Sign out' })).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /SPECS/i }))

    expect(await screen.findByText('Build from what matters.')).toBeInTheDocument()
    expect(screen.getByText('person@example.test')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Sign out' })).toBeInTheDocument()
  })

  it('passes metrics into Manual Builder so an empty in-progress build renders without a runtime error', () => {
    render(<App />)

    fireEvent.click(screen.getByRole('button', { name: 'Manual builder' }))

    expect(screen.getByRole('heading', { name: 'Choose each relationship yourself.' })).toBeInTheDocument()
    expect(screen.getAllByText('Not selected')).toHaveLength(8)
    expect(screen.getByText('$0')).toBeInTheDocument()
  })

  it('adds the selected catalog part before opening Manual Builder', async () => {
    api.listAllComponents.mockResolvedValue({ items: [{ id: 'cpu-id', category: 'cpu', manufacturer: 'Fixture', model_name: 'CPU', specifications: {} }] })
    render(<App />)

    fireEvent.click(screen.getByRole('button', { name: 'Catalog' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Use in builder' }))

    expect(screen.getByRole('heading', { name: 'Choose each relationship yourself.' })).toBeInTheDocument()
    expect(screen.getByText('Fixture CPU')).toBeInTheDocument()
  })

  it('opens compatibility inspection for an empty manual build', () => {
    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: 'Manual builder' }))
    fireEvent.click(screen.getByRole('button', { name: /Inspect compatibility/ }))
    expect(screen.getByRole('dialog')).toHaveTextContent('Compatibility needs attention')
  })

  it('opens an empty saved build without crashing before compatibility is available', async () => {
    savedBuildsApi.list.mockResolvedValue([{ id: 'empty-build', name: 'Empty draft', components: {} }])
    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: /My builds/ }))
    fireEvent.click(await screen.findByRole('button', { name: 'Open', exact: true }))
    expect(screen.getByRole('button', { name: /Inspect compatibility/ })).toBeInTheDocument()
    expect(screen.getByText('Incomplete', { exact: true })).toBeInTheDocument()
  })

  it('shows a saved-build error and retries the list request', async () => {
    savedBuildsApi.list.mockRejectedValueOnce(new Error('Saved builds are temporarily unavailable.')).mockResolvedValueOnce([])
    render(<App />)

    await waitFor(() => expect(savedBuildsApi.list).toHaveBeenCalledTimes(1))
    fireEvent.click(screen.getByRole('button', { name: /My builds/i }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Saved builds are temporarily unavailable.')
    expect(screen.queryByText('No saved builds yet.')).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Retry' }))
    await waitFor(() => expect(savedBuildsApi.list).toHaveBeenCalledTimes(2))
  })

  it('shows only a loading state while saved builds are loading', async () => {
    savedBuildsApi.list.mockReturnValue(new Promise(() => {}))
    render(<App />)

    fireEvent.click(screen.getByRole('button', { name: /My builds/i }))

    expect(await screen.findByText('Loading your saved builds…')).toBeInTheDocument()
    expect(screen.queryByText('No saved builds yet.')).not.toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('keeps an existing saved list when refreshing it fails', async () => {
    savedBuildsApi.list.mockResolvedValueOnce([{ id: 'existing', name: 'Existing build', components: {} }]).mockRejectedValueOnce(new Error('Refresh failed.'))
    savedBuildsApi.update.mockRejectedValueOnce(new Error('Rename failed.'))
    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: /My builds/ }))
    expect(await screen.findByText('Existing build')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Rename' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Rename failed.')
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }))
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('Refresh failed.'))
    expect(screen.getByText('Existing build')).toBeInTheDocument()
    expect(screen.queryByText('No saved builds yet.')).not.toBeInTheDocument()
  })

  it('shows the empty state only after a successful saved-build load', async () => {
    render(<App />)

    fireEvent.click(screen.getByRole('button', { name: /My builds/i }))

    expect(await screen.findByText('No saved builds yet.')).toBeInTheDocument()
    expect(screen.queryByText('Loading your saved builds…')).not.toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it.each([390, 768, 1280])('keeps Create a build on one line at %ipx', async (width) => {
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: width })
    render(<App />)

    fireEvent.click(screen.getByRole('button', { name: /My builds/i }))

    expect(await screen.findByRole('button', { name: /Create a build/i })).toHaveStyle({ whiteSpace: 'nowrap' })
  })

  it('shows a readable catalog connection error and retries the request', async () => {
    api.listAllComponents.mockRejectedValueOnce(new Error('The backend is unavailable. Start FastAPI and try again.')).mockResolvedValueOnce({ items: [] })
    render(<App />)

    fireEvent.click(screen.getByRole('button', { name: 'Catalog' }))
    expect(await screen.findByRole('alert')).toHaveTextContent("Can't reach the server. Check that the backend is running.")

    fireEvent.click(screen.getByRole('button', { name: 'Retry' }))
    await waitFor(() => expect(api.listAllComponents).toHaveBeenCalledTimes(2))
  })
})
