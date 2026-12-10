import { useEffect, useMemo, useReducer, useRef, useState } from 'react'
import './App.css'
import { preferences as defaultPreferences } from './data/mockData'
import { cloneBuild, getBuildMetrics, getChangedCategories, getCompatibilityRequestKey, getInstalledPsuWatts, getReplacementOptions } from './logic/buildLogic'
import { navigateWorkflow, replacementDraftFor } from './logic/navigation.js'
import { api } from './api/client'
import { mapAdvisorResponse, mapCatalogResponse, mapCompatibilityResponse, mapRecommendationResponse, mergeRecommendationCatalog, toRecommendationRequest } from './api/mappers'
import { savedBuildsApi } from './api/builds'
import { useAuth } from './auth/context'
import { importDismissalKey, readDeviceBuilds, removeImportedDeviceBuilds, toImportBuild } from './logic/deviceBuilds'
import heroVideo from './assets/specs-hero.mp4'
import { ModalOverlay } from './components/ModalOverlay'
import { RequestError } from './components/RequestError'

const stepKeys = ['home', 'preferences', 'recommendation', 'compatibility', 'replacement', 'updated']
const stepLabels = ['Home', 'Brief', 'Recommendation', 'Compatibility', 'Replacement', 'Updated build']
const initialState = { page: 'preferences', lastPage: 'preferences', history: [], future: [], openPanel: null, preferencesDraft: { ...defaultPreferences, wifiRequired: false }, originalBuild: null, currentBuild: null, replacementDraft: null, pickerCategory: null, savedBuilds: [], savedStatus: 'idle', savedError: null, saveRequest: null, failedSaveRequest: null, compareIds: [], catalog: {}, catalogStatus: 'loading', catalogError: null, recommendationRequest: null, recommendationError: null, advisorPrompt: '', advisorStatus: 'idle', advisorResult: null, advisorError: null, compatibility: null, compatibilityStatus: 'idle', compatibilityError: null, completedSteps: { home: true } }

function reducer(state, action) {
  const navigate = (page, next = {}) => navigateWorkflow(state, page, next)
  switch (action.type) {
    case 'navigate': return navigate(action.page)
    case 'go-home': return { ...state, page: 'home', lastPage: state.page === 'home' ? state.lastPage : state.page, history: state.page === 'home' ? state.history : [...state.history, state.page], future: [], openPanel: null, pickerCategory: null }
    case 'go-back': {
      const previous = state.history.at(-1)
      return previous ? { ...state, page: previous, lastPage: previous, history: state.history.slice(0, -1), future: [state.page, ...state.future], openPanel: null } : state
    }
    case 'go-forward': {
      const next = state.future[0]
      return next ? { ...state, page: next, lastPage: next, history: [...state.history, state.page], future: state.future.slice(1), openPanel: null } : state
    }
    case 'update-preference': return { ...state, preferencesDraft: { ...state.preferencesDraft, [action.key]: action.value } }
    case 'catalog-loaded': {
      const catalog = Object.fromEntries(action.items.map((item) => [item.id, item]))
      return { ...state, catalog, catalogStatus: 'ready', catalogError: null }
    }
    case 'catalog-error': return { ...state, catalogStatus: 'error', catalogError: action.error }
    case 'generate-build': return navigate('generating', { recommendationRequest: toRecommendationRequest(state.preferencesDraft), recommendationError: null, completedSteps: { ...state.completedSteps, preferences: true } })
    case 'recommendation-success': {
      const catalog = mergeRecommendationCatalog(state.catalog, action.build)
      return { ...state, page: 'recommendation', lastPage: 'recommendation', future: [], catalog, originalBuild: action.build, currentBuild: cloneBuild(action.build), compatibility: action.build.compatibility, compatibilityStatus: 'ready', recommendationError: null, completedSteps: { ...state.completedSteps, recommendation: true }, replacementDraft: null }
    }
    case 'recommendation-error': return { ...state, recommendationError: action.error }
    case 'advisor-start': return { ...state, advisorStatus: 'loading', advisorResult: null, advisorError: null, advisorPrompt: action.prompt }
    case 'advisor-success': {
      const result = action.result
      if (!result.build) return { ...state, advisorStatus: result.status, advisorResult: result, advisorError: null }
      const catalog = mergeRecommendationCatalog(state.catalog, result.build)
      return { ...state, advisorStatus: 'success', advisorResult: result, advisorError: null, catalog, originalBuild: result.build, currentBuild: cloneBuild(result.build), compatibility: result.build.compatibility, compatibilityStatus: 'ready', completedSteps: { ...state.completedSteps, recommendation: true } }
    }
    case 'advisor-error': return { ...state, advisorStatus: 'error', advisorError: action.error, advisorResult: null }
    case 'compatibility-start': return { ...state, compatibilityStatus: 'loading', compatibilityError: null }
    case 'compatibility-success': return { ...state, compatibility: action.result, compatibilityStatus: 'ready', compatibilityError: null }
    case 'compatibility-error': return { ...state, compatibilityStatus: 'error', compatibilityError: action.error }
    case 'open-panel': return { ...state, openPanel: action.panel, pickerCategory: action.category || null, replacementDraft: action.panel === 'replacement' ? replacementDraftFor(state, action.category) : state.replacementDraft, completedSteps: action.panel === 'compatibility' ? { ...state.completedSteps, compatibility: true } : state.completedSteps }
    case 'close-panel': return { ...state, openPanel: null, replacementDraft: action.discard ? null : state.replacementDraft }
    case 'select-replacement': return { ...state, replacementDraft: { ...state.replacementDraft, candidateId: action.id } }
    case 'apply-replacement': {
      if (!state.replacementDraft?.candidateId) return state
      const updated = cloneBuild(state.currentBuild)
      updated.components[state.replacementDraft.category] = state.replacementDraft.candidateId
      return navigate('updated', { currentBuild: updated, openPanel: null, completedSteps: { ...state.completedSteps, replacement: true, updated: true }, replacementDraft: null })
    }
    case 'set-component': {
      const updated = cloneBuild(state.currentBuild || { id: 'manual-build', name: 'Manual build', components: {} })
      updated.components[action.category] = action.id
      return { ...state, currentBuild: updated, openPanel: null, pickerCategory: null }
    }
    case 'remove-component': {
      const updated = cloneBuild(state.currentBuild || { id: 'manual-build', name: 'Manual build', components: {} })
      delete updated.components[action.category]
      return { ...state, currentBuild: updated }
    }
    case 'save-build': return { ...state, failedSaveRequest: null, saveRequest: { build: cloneBuild(state.currentBuild || { id: 'manual-build', name: 'Manual build', components: {} }), name: action.name } }
    case 'save-build-from': return { ...state, failedSaveRequest: null, saveRequest: { build: cloneBuild(action.build), name: action.name } }
    case 'clear-save-request': return { ...state, saveRequest: null }
    case 'saved-loading': return { ...state, savedStatus: 'loading', savedError: null }
    case 'saved-loaded': return { ...state, savedBuilds: action.builds || [], savedStatus: 'ready', savedError: null }
    case 'saved-error': return { ...state, savedStatus: 'error', savedError: action.error }
    case 'saved-save-error': return { ...state, savedStatus: 'error', savedError: action.error, failedSaveRequest: state.saveRequest, saveRequest: null }
    case 'saved-created': return { ...state, savedBuilds: [...state.savedBuilds, action.build], savedStatus: 'ready', savedError: null, saveRequest: null }
    case 'saved-replaced': return { ...state, savedBuilds: state.savedBuilds.map((build) => build.id === action.build.id ? action.build : build), savedStatus: 'ready', savedError: null }
    case 'rename-build': return { ...state, savedBuilds: state.savedBuilds.map((build) => build.id === action.id ? { ...build, name: action.name } : build) }
    case 'duplicate-build': {
      const source = state.savedBuilds.find((build) => build.id === action.id)
      if (!source) return state
      return { ...state, savedBuilds: [...state.savedBuilds, { ...cloneBuild(source), id: `${source.id}-copy-${Date.now()}`, name: `${source.name} copy` }] }
    }
    case 'delete-build': return { ...state, savedBuilds: state.savedBuilds.filter((build) => build.id !== action.id), compareIds: state.compareIds.filter((id) => id !== action.id) }
    case 'toggle-compare': return { ...state, compareIds: state.compareIds.includes(action.id) ? state.compareIds.filter((id) => id !== action.id) : state.compareIds.length < 3 ? [...state.compareIds, action.id] : state.compareIds }
    case 'hydrate-builds': return { ...state, savedBuilds: action.builds || [], savedStatus: 'ready', savedError: null }
    case 'load-build': return { ...state, currentBuild: cloneBuild(action.build), originalBuild: cloneBuild(action.build) }
    case 'start-over': return { ...initialState, preferencesDraft: { ...defaultPreferences, wifiRequired: false }, savedBuilds: state.savedBuilds, savedStatus: state.savedStatus, catalog: state.catalog, catalogStatus: state.catalogStatus, catalogError: state.catalogError }
    default: return state
  }
}

function App({ onSignedOut }) {
  const [state, dispatch] = useReducer(reducer, initialState)
  const { user, signOut } = useAuth()
  const [deviceImportHiddenFor, setDeviceImportHiddenFor] = useState(null)
  const [importResult, setImportResult] = useState(null)
  const [savedReload, setSavedReload] = useState(0)
  const [catalogReload, setCatalogReload] = useState(0)
  const [compatibilityReload, setCompatibilityReload] = useState(0)
  const build = state.currentBuild
  const metrics = useMemo(() => getBuildMetrics(build || { components: {} }, state.catalog, state.compatibility), [build, state.catalog, state.compatibility])
  const compatibility = ['loading', 'error'].includes(state.compatibilityStatus) ? { status: 'unknown', errors: [], checks: [] } : !Object.keys(build?.components || {}).length ? { status: 'incomplete', errors: [], checks: [] } : state.compatibility || { status: 'unknown', errors: [], checks: [] }
  const changedCategories = useMemo(() => getChangedCategories(state.originalBuild, build), [state.originalBuild, build])
  const replacementOptions = useMemo(() => state.replacementDraft && build ? getReplacementOptions(state.replacementDraft.category, build, state.catalog) : [], [state.replacementDraft, build, state.catalog])
  const previewBuild = useMemo(() => {
    if (!state.replacementDraft?.candidateId || !build) return build
    const next = cloneBuild(build)
    next.components[state.replacementDraft.category] = state.replacementDraft.candidateId
    return next
  }, [state.replacementDraft, build])
  const [previewCompatibility, setPreviewCompatibility] = useState({ status: 'unknown', errors: [], checks: [] })
  useEffect(() => {
    const ids = previewBuild ? Object.values(previewBuild.components).filter(Boolean) : []
    if (!ids.length) return undefined
    let cancelled = false
    api.checkCompatibility(ids).then((response) => { if (!cancelled) setPreviewCompatibility(mapCompatibilityResponse(response, state.catalog)) }).catch(() => { if (!cancelled) setPreviewCompatibility({ status: 'unknown', errors: [{ explanation: 'Unable to check this preview.' }], checks: [] }) })
    return () => { cancelled = true }
  }, [previewBuild, state.catalog])
  useEffect(() => {
    let cancelled = false
    api.listAllComponents().then((response) => { if (!cancelled) dispatch({ type: 'catalog-loaded', items: mapCatalogResponse(response) }) }).catch((error) => { if (!cancelled) dispatch({ type: 'catalog-error', error: error.message }) })
    return () => { cancelled = true }
  }, [catalogReload])
  useEffect(() => {
    if (state.page !== 'generating' || !state.recommendationRequest) return undefined
    let cancelled = false
    api.recommend(state.recommendationRequest).then((response) => { if (!cancelled) dispatch({ type: 'recommendation-success', build: mapRecommendationResponse(response) }) }).catch((error) => { if (!cancelled) dispatch({ type: 'recommendation-error', error: error.message }) })
    return () => { cancelled = true }
  }, [state.page, state.recommendationRequest])
  useEffect(() => {
    if (!build || state.page === 'recommendation') return undefined
    const ids = getCompatibilityRequestKey(build).split('|').filter(Boolean)
    if (!ids.length) return undefined
    dispatch({ type: 'compatibility-start' })
    let cancelled = false
    api.checkCompatibility(ids).then((response) => { if (!cancelled) dispatch({ type: 'compatibility-success', result: mapCompatibilityResponse(response, state.catalog) }) }).catch((error) => { if (!cancelled) dispatch({ type: 'compatibility-error', error: error.message }) })
    return () => { cancelled = true }
  }, [build, state.page, state.catalog, compatibilityReload])
  useEffect(() => {
    if (!user) return undefined
    let cancelled = false
    dispatch({ type: 'saved-loading' })
    savedBuildsApi.list().then((builds) => { if (!cancelled) dispatch({ type: 'saved-loaded', builds }) }).catch((error) => {
      if (!cancelled) {
        dispatch({ type: 'saved-error', error: error.message })
      }
    })
    return () => { cancelled = true }
  }, [user, savedReload])
  const deviceBuilds = useMemo(() => user && deviceImportHiddenFor !== user.id && !window.localStorage.getItem(importDismissalKey(user.id)) ? readDeviceBuilds() : [], [deviceImportHiddenFor, user])

  useEffect(() => {
    if (!state.saveRequest) return undefined
    if (!user) {
      dispatch({ type: 'clear-save-request' })
      return undefined
    }
    let cancelled = false
    savedBuildsApi.create(state.saveRequest.build, state.saveRequest.name).then((saved) => {
      if (!cancelled) dispatch({ type: 'saved-created', build: saved })
    }).catch((error) => {
      if (!cancelled) {
        dispatch({ type: 'saved-save-error', error: error.message })
      }
    })
    return () => { cancelled = true }
  }, [state.saveRequest, user])
  function saveBuild(name, sourceBuild) {
    dispatch({ type: 'save-build-from', name, build: sourceBuild })
  }
  async function updateBuild(saved, name) {
    try {
      dispatch({ type: 'saved-replaced', build: await savedBuildsApi.update(saved, name) })
    } catch (error) {
      dispatch({ type: 'saved-error', error: error.message })
    }
  }
  async function deleteBuild(id) {
    try {
      await savedBuildsApi.remove(id)
      dispatch({ type: 'delete-build', id })
    } catch (error) {
      dispatch({ type: 'saved-error', error: error.message })
    }
  }
  function retrySavedBuilds() {
    setSavedReload((value) => value + 1)
  }
  function retryCatalog() {
    setCatalogReload((value) => value + 1)
  }
  async function importDeviceBuilds() {
    try {
      const result = await savedBuildsApi.import(deviceBuilds.map(toImportBuild))
      const skipped = new Set(result.skipped.map((item) => item.index))
      const importedIndexes = deviceBuilds.map((_, index) => index).filter((index) => !skipped.has(index))
      removeImportedDeviceBuilds(importedIndexes)
      setDeviceImportHiddenFor(user?.id || null)
      setImportResult(`Imported ${result.imported.length} of ${deviceBuilds.length}.${result.skipped.length ? ` ${result.skipped.map((item) => item.reason).join(' ')}` : ''}`)
      dispatch({ type: 'saved-loaded', builds: await savedBuildsApi.list() })
    } catch (error) {
      dispatch({ type: 'saved-error', error: error.message })
    }
  }
  function skipDeviceImport() {
    if (user) window.localStorage.setItem(importDismissalKey(user.id), 'true')
    setDeviceImportHiddenFor(user?.id || null)
  }
  async function handleSignOut() {
    try { await signOut() } finally { onSignedOut?.() }
  }

  const requestFeedback = <>{state.failedSaveRequest && <RequestError title="We could not save your build." message={state.savedError} action="Retry save" onRetry={() => dispatch({ type: 'save-build-from', ...state.failedSaveRequest })} />}{state.compatibilityError && <RequestError title="We could not check compatibility." message={state.compatibilityError} action="Retry compatibility" onRetry={() => setCompatibilityReload(value => value + 1)} />}</>

  if (state.page === 'home') return <HomeRedesign state={state} dispatch={dispatch} user={user} onSignOut={handleSignOut} />
  return <div className="app-shell"><Header dispatch={dispatch} state={state} user={user} onSignOut={handleSignOut} /><main className="page-frame"><JourneyProgress state={state} dispatch={dispatch} />{requestFeedback}{state.page === 'advisor' && <AdvisorScreen state={state} dispatch={dispatch} />}{state.page === 'preferences' && <Preferences state={state} dispatch={dispatch} />}{state.page === 'generating' && <Generating error={state.recommendationError} onRetry={() => dispatch({ type: 'generate-build' })} />}{['recommendation', 'updated'].includes(state.page) && build && <BuildWorkspace state={state} dispatch={dispatch} build={build} catalog={state.catalog} metrics={metrics} compatibility={compatibility} changedCategories={changedCategories} />}{state.page === 'catalog' && <CatalogScreen dispatch={dispatch} catalog={state.catalog} status={state.catalogStatus} error={state.catalogError} onRetry={retryCatalog} />}{state.page === 'manual' && <ManualBuilder state={state} dispatch={dispatch} build={build || { id: 'manual-build', name: 'Manual build', components: {} }} catalog={state.catalog} metrics={metrics} compatibility={compatibility} />}{state.page === 'saved' && <SavedBuilds state={state} dispatch={dispatch} onDelete={deleteBuild} onRetry={retrySavedBuilds} onRename={(saved) => updateBuild(saved, `${saved.name} renamed`)} onDuplicate={(saved) => saveBuild(`${saved.name} copy`, saved)} />}{state.page === 'compare' && <CompareBuilds state={state} dispatch={dispatch} catalog={state.catalog} />}</main>{deviceBuilds.length > 0 && <DeviceImportPrompt count={deviceBuilds.length} onImport={importDeviceBuilds} onSkip={skipDeviceImport} />}{importResult && <div className="import-result" role="status">{importResult}</div>}{state.openPanel === 'compatibility' && compatibility && <CompatibilityPanel compatibility={compatibility} onClose={() => dispatch({ type: 'close-panel' })} dispatch={dispatch} />}{state.openPanel === 'replacement' && <ReplacementPanel state={state} dispatch={dispatch} currentBuild={build} catalog={state.catalog} options={replacementOptions} previewCompatibility={previewCompatibility} />}{state.openPanel === 'catalog' && <CatalogPicker category={state.pickerCategory} dispatch={dispatch} catalog={state.catalog} status={state.catalogStatus} error={state.catalogError} />}</div>
}

function Brand({ onClick }) { return <button className="brand-button brand-mark" onClick={onClick}><span>SP</span> SPECS</button> }
/* Legacy Home implementation removed from the rendered application.
function Home({ state, dispatch }) {
  const hasBuild = Boolean(state.currentBuild)
  const resumePage = state.page === 'home' ? (state.lastPage !== 'home' ? state.lastPage : (state.currentBuild ? 'recommendation' : 'preferences')) : state.page
  return <div className="home-page"><header className="home-nav"><Brand onClick={() => dispatch({ type: 'go-home' })} /><div className="nav-meta"><span className="system-led" /> local prototype / sample data <button className="quiet-link" onClick={() => dispatch({ type: 'start-over' })}>Start over</button></div></header><main className="home-hero page-frame"><div className="hero-copy"><p className="eyebrow">PartsFoundry / hardware workbench</p><h1>Assemble the system behind the experience.</h1><p className="hero-description">A recommendation engine for first-time builders. Start with intent, inspect the relationships, then change one decision and see the whole system respond.</p><div className="hero-actions"><button className="button button-primary" onClick={() => dispatch({ type: 'navigate', page: hasBuild ? resumePage : 'preferences' })}>{hasBuild ? 'Resume this build' : 'Define your build brief'} <span aria-hidden="true">→</span></button>{hasBuild && <button className="button button-quiet" onClick={() => dispatch({ type: 'start-over' })}>Start a new build</button>}</div><p className="micro-note">No account. No live catalog. Prices and specifications are sample prototype data.</p></div><SchematicHero build={state.currentBuild} /></main><section className="home-instrument page-frame"><div className="instrument-intro"><span className="eyebrow">The workbench logic</span><strong>From brief to build state</strong><p>Every component is a relationship. PartsFoundry keeps those relationships visible.</p></div><div className="instrument-track"><span className="track-line" /><div><b>01</b><strong>Brief</strong><small>Budget + intent</small></div><div><b>02</b><strong>Map</strong><small>Parts + constraints</small></div><div><b>03</b><strong>Check</strong><small>Fit + power</small></div><div><b>04</b><strong>Adjust</strong><small>Trade-offs</small></div></div></section><footer className="home-footer page-frame"><span>PartsFoundry / local prototype</span><span>Manual build · Compare · Saved builds <em>secondary concepts</em></span></footer></div>
}

function SchematicHero({ build }) {
  const gpu = build ? components[build.components.gpu] : components.gpu01
  return <div className="schematic-hero" aria-label="PartsFoundry system schematic"><div className="schematic-topline"><span>SYS / 1440P-01</span><span>REV 02.6</span></div><div className="schematic-board"><span className="board-label board-label-a">CPU</span><span className="board-label board-label-b">GPU</span><span className="board-label board-label-c">MEM</span><span className="board-label board-label-d">PWR</span><div className="node node-cpu"><b>CPU</b><strong>AM5</strong></div><div className="node node-board"><b>BOARD</b><strong>B650</strong></div><div className="node node-memory"><b>MEM</b><strong>32 GB</strong></div><div className="node node-gpu"><b>GPU</b><strong>{gpu.performance}</strong></div><div className="node node-power"><b>PSU</b><strong>750 W</strong></div><i className="connector connector-a" /><i className="connector connector-b" /><i className="connector connector-c" /><i className="connector connector-d" /><span className="crosshair crosshair-a" /><span className="crosshair crosshair-b" /></div><div className="schematic-footer"><span><i className="signal signal-pass" /> compatible baseline</span><span>8 modules / 7 checks</span></div></div>
}

*/
function HomeRedesign({ state, dispatch, user, onSignOut }) {
  const hasBuild = Boolean(state.currentBuild)
  const resumePage = state.lastPage !== 'home' ? state.lastPage : (state.currentBuild ? 'recommendation' : 'preferences')
  const videoRef = useRef(null)
  useEffect(() => { const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches; if (reduceMotion && videoRef.current) videoRef.current.pause() }, [])
  return <div className="home-page home-redesign"><header className="home-nav"><Brand onClick={() => dispatch({ type: 'go-home' })} /><div className="nav-meta"><span className="account-email">{user?.email}</span>{hasBuild && <button className="quiet-link" onClick={() => dispatch({ type: 'start-over' })}>Start over</button>}<button className="quiet-link" onClick={onSignOut}>Sign out</button></div></header><main className="home-hero"><div className="hero-media" role="img" aria-label="A premium gaming PC revealing its internal hardware"><div className="hero-media-fallback" aria-hidden="true"><span>SPECS</span></div><video ref={videoRef} className="hero-video" autoPlay muted loop playsInline preload="metadata" aria-hidden="true"><source src={heroVideo} type="video/mp4" /></video><div className="hero-scrim" aria-hidden="true" /></div><div className="hero-copy page-frame"><p className="eyebrow">PC configuration, made legible</p><h1>Build from what matters.</h1><p className="hero-description">Tell SPECS what you need. Get a system you can understand, inspect, and change.</p><div className="hero-actions"><button className="button button-primary" onClick={() => dispatch({ type: 'navigate', page: hasBuild ? resumePage : 'preferences' })}>{hasBuild ? 'Resume this build' : 'Define your build brief'} <span aria-hidden="true">→</span></button>{hasBuild && <button className="button button-quiet" onClick={() => dispatch({ type: 'start-over' })}>Start a new build</button>}</div></div></main><section className="home-method page-frame"><div className="method-intro"><p className="eyebrow">A clearer way to choose</p><h2>The parts are only the beginning.</h2><p>SPECS keeps budget, performance, power, and compatibility in the same conversation.</p></div><div className="method-list"><div><b>01</b><strong>Start with intent</strong><span>Describe the work your system needs to do.</span></div><div><b>02</b><strong>See the relationships</strong><span>Understand why each component belongs.</span></div><div><b>03</b><strong>Change one decision</strong><span>See the tradeoffs before you commit.</span></div></div></section><footer className="home-footer page-frame"><span>SPECS</span><span>Define. Inspect. Adjust.</span></footer></div>
}

function Header({ dispatch, state, user, onSignOut }) { const label = state.catalogStatus === 'ready' ? 'Backend catalog' : state.catalogStatus === 'error' ? 'Catalog unavailable' : 'Loading catalog'; return <header className="app-header"><Brand onClick={() => dispatch({ type: 'go-home' })} /><nav className="header-nav" aria-label="Primary navigation"><button onClick={() => dispatch({ type: 'navigate', page: 'advisor' })}>AI advisor</button><button onClick={() => dispatch({ type: 'navigate', page: 'catalog' })}>Catalog</button><button onClick={() => dispatch({ type: 'navigate', page: 'manual' })}>Manual builder</button><button onClick={() => dispatch({ type: 'navigate', page: 'saved' })}>My builds {state.savedBuilds.length > 0 && `(${state.savedBuilds.length})`}</button></nav><div className="header-right"><button className="header-home" onClick={() => dispatch({ type: 'go-home' })}>Home</button><span className="sample-badge">{label}</span><span className="account-email">{user?.email}</span><button className="header-home" onClick={onSignOut}>Sign out</button><button className="start-over" onClick={() => dispatch({ type: 'start-over' })}>Start over</button></div></header> }

function JourneyProgress({ state, dispatch }) {
  const active = state.openPanel === 'compatibility' ? 'compatibility' : state.openPanel === 'replacement' ? 'replacement' : state.page === 'updated' ? 'updated' : state.page === 'recommendation' ? 'recommendation' : state.page === 'preferences' || state.page === 'generating' ? 'preferences' : 'home'
  const canVisit = (key) => key === 'home' || (key === 'preferences' && state.completedSteps.preferences) || (key === 'recommendation' && state.completedSteps.recommendation) || (key === 'compatibility' && state.currentBuild) || (key === 'replacement' && state.currentBuild) || (key === 'updated' && state.completedSteps.updated)
  return <nav className="journey-progress" aria-label="Build journey"><div className="progress-steps">{stepKeys.map((key, index) => { const available = canVisit(key); return <button type="button" key={key} className={`progress-step ${active === key ? 'is-current' : ''} ${state.completedSteps[key] ? 'is-complete' : ''} ${available ? 'is-available' : 'is-unavailable'}`} disabled={!available} onClick={() => key === 'compatibility' ? dispatch({ type: 'open-panel', panel: 'compatibility' }) : key === 'replacement' ? dispatch({ type: 'open-panel', panel: 'replacement', category: 'gpu' }) : dispatch({ type: 'navigate', page: key === 'home' ? 'home' : key === 'preferences' ? 'preferences' : key === 'updated' ? 'updated' : 'recommendation' })}><span>{String(index + 1).padStart(2, '0')}</span>{stepLabels[index]}</button> })}</div><div className="history-controls"><button type="button" onClick={() => dispatch({ type: 'go-back' })} disabled={!state.history.length} aria-label="Go back">←</button><button type="button" onClick={() => dispatch({ type: 'go-forward' })} disabled={!state.future.length} aria-label="Go forward">→</button></div></nav>
}

function AdvisorScreen({ state, dispatch }) {
  const [prompt, setPrompt] = useState(state.advisorPrompt)
  const result = state.advisorResult
  const build = result?.build
  const submit = async (event) => {
    event.preventDefault()
    const trimmed = prompt.trim()
    if (!trimmed) return
    dispatch({ type: 'advisor-start', prompt: trimmed })
    try {
      const response = await api.advise(trimmed)
      dispatch({ type: 'advisor-success', result: mapAdvisorResponse(response) })
    } catch (error) {
      dispatch({ type: 'advisor-error', error: error.message })
    }
  }
  return <section className="flow-section advisor-screen"><div className="screen-heading"><div><p className="eyebrow">AI advisor / Natural language brief</p><h2>Describe the system you want.</h2><p>Tell SPECS about your workload, budget, resolution, storage, or any other priorities. The backend validates the resulting parts against the catalog.</p></div><span className="advisor-note">Gemini interprets intent. SPECS validates the build.</span></div><form className="advisor-form" onSubmit={submit}><label htmlFor="advisor-prompt">Your build requirements</label><textarea id="advisor-prompt" value={prompt} onChange={(event) => setPrompt(event.target.value)} placeholder="Example: I need a quiet 1440p gaming PC for around $1,500 with at least 2 TB of storage." maxLength={4000} rows={5} /><div className="advisor-form-footer"><span>{prompt.length}/4000</span><button className="button button-primary" type="submit" disabled={state.advisorStatus === 'loading' || !prompt.trim()}>{state.advisorStatus === 'loading' ? 'Building your recommendation…' : 'Ask the advisor'} <span aria-hidden="true">→</span></button></div></form>{state.advisorStatus === 'loading' && <div className="advisor-state advisor-loading" role="status"><strong>Reading your requirements and checking the catalog.</strong><span>This can take a moment.</span></div>}{(state.advisorStatus === 'error' || ['invalid', 'infeasible', 'unavailable'].includes(result?.status)) && <div className="advisor-state advisor-error" role="alert"><strong>{result?.status === 'unavailable' ? 'The advisor is temporarily unavailable.' : result?.message || 'We could not complete that request.'}</strong><span>{state.advisorError || 'Try adding a budget and a clear use case, then submit again.'}</span></div>}{build && <div className="advisor-result"><div className="advisor-result-heading"><div><p className="eyebrow">Recommendation / Validated result</p><h3>{build.name}</h3><p>{result.explanation || result.message}</p></div><div className="advisor-result-actions"><StatusBadge compatibility={build.compatibility} /><button className="button button-dark" onClick={() => dispatch({ type: 'navigate', page: 'recommendation' })}>Open in build workspace <span aria-hidden="true">→</span></button></div></div><div className="advisor-overview"><div><span>Illustrative total</span><strong>${build.estimatedTotalPrice.toLocaleString()}</strong></div><div><span>Compatibility</span><strong className="pass-text">{formatCompatibilityStatus(build.compatibility)}</strong></div><div><span>Explanation source</span><strong>{result.explanationSource === 'gemini' ? 'Gemini' : 'SPECS fallback'}</strong></div></div><div className="advisor-components">{Object.entries(build.components).map(([category, id]) => <ComponentRow key={category} category={category} item={state.catalog[id]} onReplace={() => dispatch({ type: 'navigate', page: 'recommendation' })} changed={false} />)}</div><p className="form-disclaimer">Prices are illustrative catalog estimates, not live retailer prices.</p></div>}</section>
}

function Preferences({ state, dispatch }) {
  const update = (key, value) => dispatch({ type: 'update-preference', key, value })
  const budgetError = state.preferencesDraft.budget !== '' && Number(state.preferencesDraft.budget) < 500
  return <section className="flow-section preferences-layout"><div className="section-intro"><p className="eyebrow">01 / Define the brief</p><h2>What should the system make easy?</h2><p>Set the constraints that matter. The recommendation will spend attention where your experience needs it most.</p><div className="brief-readout"><span className="eyebrow">Live brief</span><strong>${state.preferencesDraft.budget || '—'}</strong><div><span>{state.preferencesDraft.workload}</span><span>{state.preferencesDraft.resolution}</span><span>{Number(state.preferencesDraft.storageGb || 0) / 1000 || '—'} TB</span></div></div></div><form className="preference-form" onSubmit={(event) => { event.preventDefault(); if (!state.preferencesDraft.budget || budgetError) return; dispatch({ type: 'generate-build' }) }}><Field label="Budget" hint="Complete parts budget" htmlFor="budget"><div className={`currency-input ${budgetError ? 'has-error' : ''}`}><span>$</span><input id="budget" required min="500" type="number" value={state.preferencesDraft.budget} onChange={(e) => update('budget', e.target.value)} aria-describedby="budget-help" /><span>USD</span></div>{budgetError && <small className="field-error" id="budget-help">Enter at least $500.</small>}</Field><Field label="Primary use"><div className="choice-grid workload-grid">{[['gaming', 'Gaming', 'Frame rate first'], ['development', 'Software development', 'Code, tools, virtual machines'], ['creation', 'Content creation', 'Video, 3D, streaming'], ['productivity', 'Productivity', 'Office, research, multitasking'], ['general', 'General purpose', 'A balanced everyday system']].map(([value, title, copy]) => <Choice key={value} value={value} title={title} copy={copy} checked={state.preferencesDraft.workload === value} onChange={() => update('workload', value)} />)}</div></Field>{state.preferencesDraft.workload === 'gaming' && <Field label="Gaming target" hint="Performance anchor"><div className="segmented-control">{['1080p', '1440p', '4K'].map((value) => <label key={value} className={state.preferencesDraft.resolution === value ? 'selected' : ''}><input type="radio" name="resolution" checked={state.preferencesDraft.resolution === value} onChange={() => update('resolution', value)} />{value}</label>)}</div></Field>}<div className="form-row"><Field label="Minimum storage" htmlFor="storage"><select id="storage" value={state.preferencesDraft.storageGb} onChange={(e) => update('storageGb', e.target.value)}><option value="1000">1 TB</option><option value="2000">2 TB</option><option value="4000">4 TB</option></select></Field><div className="field"><div className="field-label"><span>Network</span></div><p className="form-disclaimer">Verified Wi-Fi compatibility is unavailable with the current catalog data.</p></div></div><button className="button button-primary button-wide" type="submit">Generate recommendation <span aria-hidden="true">→</span></button><p className="form-disclaimer">Mock catalog only. Prices, specifications, and performance estimates are illustrative.</p></form></section>
}
function Field({ label, hint, htmlFor, children }) { return <div className="field"><div className="field-label"><label htmlFor={htmlFor}>{label}</label>{hint && <span>{hint}</span>}</div>{children}</div> }
function Choice({ value, title, copy, checked, onChange }) { return <label className={`choice-card ${checked ? 'selected' : ''}`}><input type="radio" name="workload" value={value} checked={checked} onChange={onChange} /><span><b>{title}</b><small>{copy}</small></span><i aria-hidden="true">{checked ? '✓' : ''}</i></label> }

function Generating({ error, onRetry }) { const [slow, setSlow] = useState(false); useEffect(() => { const timer = setTimeout(() => setSlow(true), 4000); return () => clearTimeout(timer) }, []); if (error) return <section className="generating-state"><p className="eyebrow">02 / Build synthesis</p><h2>We could not complete that request.</h2><p>{error}</p><button className="button button-primary" onClick={onRetry}>Try again</button><p className="form-disclaimer">No mock result was substituted.</p></section>; return <section className="generating-state"><div className="assembly-schematic"><span className="assembly-line line-one" /><span className="assembly-line line-two" /><b>ASSEMBLING / 03</b><span className="assembly-node">GPU</span><span className="assembly-node">CPU</span><span className="assembly-node">FIT</span></div><p className="eyebrow">02 / Build synthesis</p><h2>Mapping the right balance.</h2><p>Comparing the live catalog against your budget, target, and compatibility rules.</p><div className="loading-list"><span>Match performance to intent</span><span>Validate component relationships</span><span>Reserve room for upgrades</span></div>{slow && <p className="form-disclaimer">The backend is taking longer than usual. Please keep this window open.</p>}</section> }

function BuildWorkspace({ state, dispatch, build, catalog, metrics, compatibility, changedCategories }) {
  const components = catalog
  const isUpdated = state.page === 'updated'
  const hasChanges = changedCategories.length > 0
  const title = isUpdated ? (hasChanges ? 'The system after one deliberate change.' : 'The original recommendation, restored.') : `${build.name || 'Recommended system'}.`
  const description = `${isUpdated ? (hasChanges ? 'Review the effect of your replacement, then inspect the relationships again.' : 'Nothing is different from the original recommendation.') : 'A configuration shaped around your brief, with the reasoning kept visible.'} Hardware specifications and compatibility checks come from the backend; prices are illustrative demo values, not live retailer prices.`
  return <section className="flow-section build-section"><div className="build-heading"><div><p className="eyebrow">{isUpdated ? '06 / Updated build' : '03 / Recommendation'}</p><h2>{title}</h2><p>{description}</p></div><div className="build-actions"><StatusBadge compatibility={compatibility} /><span className="sample-note">MOCK PRICES / SEP 2026</span><div className="top-actions"><button className="button button-primary" onClick={() => dispatch({ type: 'save-build', name: isUpdated ? 'Updated recommendation' : 'Recommended build' })}>Save build</button><button className="button button-quiet" onClick={() => dispatch({ type: 'navigate', page: 'manual' })}>Edit manually</button></div></div></div>{isUpdated && <ChangeSummary originalBuild={state.originalBuild} currentBuild={build} catalog={components} metrics={metrics} changedCategories={changedCategories} />}<div className="build-grid"><div className="component-list"><div className="list-heading"><span>System map / {Object.keys(build.components).length} modules</span><span>Mock price</span></div>{Object.entries(build.components).map(([category, id]) => <ComponentRow key={category} category={category} item={components[id]} changed={changedCategories.includes(category)} onReplace={() => dispatch({ type: 'open-panel', panel: 'replacement', category })} />)}</div><aside className="build-summary"><div className="summary-top"><span className="summary-label">Estimated total</span><strong>${metrics.total.toLocaleString()}</strong><span className="summary-foot">Mock estimate, before tax or shipping</span></div><div className="metrics-grid"><Metric label="Estimated system draw" value={metrics.powerWatts ? `${metrics.powerWatts}W` : null} /><Metric label="Installed PSU capacity" value={metrics.installedPsuWatts ? `${metrics.installedPsuWatts}W` : null} /><Metric label="Compatibility" value={formatCompatibilityStatus(compatibility)} /></div><div className="reason-preview"><span className="section-kicker">Selection logic / mock reasoning</span><p>The system balances the submitted workload and budget, then protects socket, power, fit, and upgrade relationships.</p>{['cpu', 'gpu', 'motherboard', 'memory', 'psu'].map((category) => { const item = components[build.components[category]]; return item && <div className="reason-line" key={category}><span>{category}</span><b>{item.reason || 'Selected to support the current configuration.'}</b></div> })}</div><button className="button button-dark button-wide" onClick={() => dispatch({ type: 'open-panel', panel: 'compatibility' })}>Inspect compatibility <span aria-hidden="true">↗</span></button></aside></div></section>
}

function StatusBadge({ compatibility }) { return <span className={`compatible-pill ${compatibility.status === 'incompatible' ? 'is-error' : ''}`}><span>{compatibility.status === 'compatible' ? '✓' : '!'}</span>{compatibility.status === 'compatible' ? 'Compatible baseline' : `${compatibility.errors.length} issue${compatibility.errors.length > 1 ? 's' : ''} to resolve`}</span> }
function ComponentRow({ category, item, onReplace, changed }) { if (!item || typeof item !== 'object') return <div className="component-row"><div className="component-category"><span className="component-glyph">{category.slice(0, 3).toUpperCase()}</span><span><small>{category}</small><strong>Component data unavailable</strong><em>The backend returned an incomplete component record.</em></span></div><button className="replace-button" onClick={onReplace}>Retry selection</button></div>; return <div className={`component-row ${changed ? 'changed' : ''}`}><div className="component-category"><span className="component-glyph">{category.slice(0, 3).toUpperCase()}</span><span><small>{category}</small><strong>{item.name || 'Unnamed component'}</strong><em>{item.spec || 'Specifications unavailable'}</em></span></div><div className="component-price"><strong>{item.price == null ? 'No price' : `$${item.price}`}</strong><button className="replace-button" onClick={onReplace}>{changed ? 'Change again' : 'Replace'}</button></div></div> }
function formatCompatibilityStatus(compatibility) { return compatibility?.status === 'compatible' ? 'Compatible' : compatibility?.status === 'incompatible' ? 'Needs attention' : compatibility?.status === 'incomplete' ? 'Incomplete' : compatibility?.status === 'unknown' ? 'Unknown' : 'Unavailable' }
function Metric({ label, value }) { return <div className="metric"><span>{label}</span><strong>{value == null || String(value).startsWith('null') || String(value).startsWith('undefined') ? 'Unavailable' : value}</strong></div> }
function ChangeSummary({ originalBuild, currentBuild, catalog, metrics, changedCategories }) { return <div className={`change-summary ${changedCategories.length ? '' : 'is-original'}`}><span className="change-icon">{changedCategories.length ? '↗' : '↺'}</span><div><strong>{changedCategories.length ? `${changedCategories.length} component${changedCategories.length > 1 ? 's' : ''} changed` : 'Original recommendation restored'}</strong><p>{changedCategories.length ? changedCategories.map((category) => `${category}: ${catalog[currentBuild.components[category]]?.name || 'Component data unavailable'}`).join(' · ') : 'The current system matches the generated recommendation.'}</p></div><div className="change-stat"><span>Total</span><strong>${metrics.total.toLocaleString()}</strong></div><div className="change-stat"><span>Original</span><strong>${getBuildMetrics(originalBuild, catalog).total.toLocaleString()}</strong></div></div> }

function usePanelDismiss(onClose) { useEffect(() => { const onKeyDown = (event) => { if (event.key === 'Escape') onClose() }; document.addEventListener('keydown', onKeyDown); return () => document.removeEventListener('keydown', onKeyDown) }, [onClose]) }
function PanelFrame({ children, title, eyebrow, onClose }) { usePanelDismiss(onClose); return <ModalOverlay onMouseDown={(event) => { if (event.target === event.currentTarget) onClose() }}><div className="side-panel" role="dialog" aria-modal="true" aria-labelledby="panel-title" onMouseDown={(event) => event.stopPropagation()}><div className="panel-header"><div><p className="eyebrow">{eyebrow}</p><h3 id="panel-title">{title}</h3></div><button className="close-button" onClick={onClose} aria-label="Close panel">×</button></div>{children}</div></ModalOverlay> }
function CompatibilityPanel({ compatibility, onClose, dispatch }) { return <PanelFrame eyebrow="04 / System inspection" title={compatibility.status === 'compatible' ? 'Everything fits together.' : 'Resolve the relationship.'} onClose={onClose}><div className={`panel-status ${compatibility.status === 'incompatible' ? 'error' : ''}`}><span>{compatibility.status === 'compatible' ? '✓' : '!'}</span><div><strong>{compatibility.status === 'compatible' ? 'Compatible configuration' : 'Compatibility needs attention'}</strong><p>{compatibility.status === 'compatible' ? 'All simplified prototype checks passed for the current system.' : 'One or more parts are asking for a different relationship.'}</p></div></div><div className="checks-list">{compatibility.checks.map((check) => <div className={`check-row ${check.status === 'error' ? 'error' : ''}`} key={check.id}><span className="check-mark">{check.status === 'pass' ? '✓' : '!'}</span><div><strong>{check.title}</strong><p>{check.explanation}</p><small>{check.components}</small>{check.status === 'error' && <button className="inline-action" onClick={() => dispatch({ type: 'open-panel', panel: 'replacement', category: check.id === 'socket' ? 'motherboard' : check.id === 'memory' ? 'memory' : check.id === 'gpu-clearance' ? 'gpu' : 'psu' })}>Resolve with a replacement ↗</button>}</div></div>)}</div><div className="panel-note"><strong>Prototype rule set</strong><p>Socket, memory generation, form factor, power headroom, GPU clearance, cooling, and storage interface are checked locally against sample specifications.</p></div></PanelFrame> }
function ReplacementPanel({ state, dispatch, currentBuild, catalog, options, previewCompatibility }) { const category = state.replacementDraft.category; const current = catalog[currentBuild?.components?.[category]]; const selected = state.replacementDraft.candidateId ? catalog[state.replacementDraft.candidateId] : null; return <PanelFrame eyebrow="05 / Component trade-off" title={`Tune the ${category}.`} onClose={() => dispatch({ type: 'close-panel', discard: true })}><div className="current-part"><span>Current module</span><strong>{current?.name || 'Component data unavailable'}</strong><small>{current ? `$${current.price ?? '—'} · ${current.spec || 'Specifications unavailable'}` : 'The backend did not return this component record.'}</small></div><div className="replacement-options">{options.map((item) => <label className={`replacement-option ${state.replacementDraft.candidateId === item.id ? 'selected' : ''}`} key={item.id}><input type="radio" name="replacement" checked={state.replacementDraft.candidateId === item.id} onChange={() => dispatch({ type: 'select-replacement', id: item.id })} /><span className="option-copy"><strong>{item.name}</strong><small>{item.spec}</small><em>{item.reason}</em><i>{item.tradeoff}</i></span><span className="option-price">${item.price}</span></label>)}</div>{selected && current && <div className="preview-block"><div><span>Price delta</span><strong>{selected.price - current.price >= 0 ? '+' : ''}${selected.price - current.price}</strong></div><div><span>Compatibility</span><strong className={previewCompatibility.status === 'compatible' ? 'pass-text' : 'error-text'}>{previewCompatibility.status === 'compatible' ? 'Pass' : `${previewCompatibility.errors.length} issue`}</strong></div></div>}{selected && previewCompatibility.status === 'incompatible' && <div className="preview-warning"><strong>Preview is not compatible yet.</strong><p>{previewCompatibility.errors[0].explanation}</p><span>Choose a compatible option or apply this to inspect the updated system.</span></div>}<button className="button button-primary button-wide" disabled={!selected || !current} onClick={() => dispatch({ type: 'apply-replacement' })}>Apply this trade-off <span aria-hidden="true">→</span></button></PanelFrame> }

function CatalogScreen({ dispatch, catalog, status, error, onRetry }) {
  const components = catalog
  const [query, setQuery] = useState('')
  const [category, setCategory] = useState('all')
  if (status === 'loading') return <section className="flow-section catalog-screen"><div className="empty-state"><strong>Loading the backend catalog…</strong><p>Connecting to the PostgreSQL-backed component service.</p></div></section>
  if (status === 'error') return <section className="flow-section catalog-screen"><div className="empty-state" role="alert"><strong>Can't reach the server. Check that the backend is running.</strong><p>{error}</p><button className="button button-quiet" onClick={onRetry}>Retry</button></div></section>
  const categories = ['all', ...new Set(Object.values(components).map((item) => item.category))]
  const items = Object.values(components).filter((item) => (category === 'all' || item.category === category) && `${item.name} ${item.spec}`.toLowerCase().includes(query.toLowerCase()))
  return <section className="flow-section catalog-screen"><div className="screen-heading"><div><p className="eyebrow">Catalog / Discover components</p><h2>Find the part that fits the system.</h2><p>Search the mock catalog, inspect technical details, then add a component to the manual builder.</p></div><button className="button button-primary" onClick={() => dispatch({ type: 'navigate', page: 'manual' })}>Open manual builder <span aria-hidden="true">→</span></button></div><div className="catalog-tools"><label><span className="sr-only">Search components</span><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search by name or specification" /></label><div className="filter-row" aria-label="Filter by category">{categories.map((item) => <button className={category === item ? 'selected' : ''} key={item} onClick={() => setCategory(item)}>{item}</button>)}</div></div><div className="catalog-list">{items.map((item) => <article className="catalog-item" key={item.id}><div><p className="section-kicker">{item.category}</p><h3>{item.name}</h3><p>{item.spec}</p><details><summary>View technical details</summary><p>{item.reason || 'Mock catalog component for the current GUI workflow.'} {item.tradeoff || 'Specifications and performance values are illustrative.'}</p></details></div><div className="catalog-item-meta"><strong>${item.price}</strong><button className="replace-button" onClick={() => { dispatch({ type: 'set-component', category: item.category, id: item.id }); dispatch({ type: 'navigate', page: 'manual' }) }}>Use in builder</button></div></article>)}{items.length === 0 && <div className="empty-state"><strong>No mock components match that search.</strong><p>Try another category or search term.</p></div>}</div><p className="form-disclaimer">Mock catalog. Prices and specifications are illustrative, not retailer data.</p></section>
}

function CatalogPicker({ category, dispatch, catalog }) {
  const components = catalog
  const [query, setQuery] = useState('')
  const items = Object.values(components).filter((item) => (!category || item.category === category) && `${item.name} ${item.spec}`.toLowerCase().includes(query.toLowerCase()))
  return <PanelFrame eyebrow="Manual builder / Component catalog" title={`Choose a ${category || 'component'}.`} onClose={() => dispatch({ type: 'close-panel' })}><input className="panel-search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search this category" aria-label="Search components" /><div className="picker-list">{items.map((item) => <button className="picker-option" key={item.id} onClick={() => dispatch({ type: 'set-component', category, id: item.id })}><span><strong>{item.name}</strong><small>{item.spec}</small></span><b>${item.price}</b></button>)}</div></PanelFrame>
}

function ManualBuilder({ dispatch, build, catalog, metrics, compatibility }) {
  const components = catalog
  return <section className="flow-section manual-screen"><div className="screen-heading"><div><p className="eyebrow">Manual builder / Assemble</p><h2>Choose each relationship yourself.</h2><p>Start from the mock configuration, then add, remove, or replace any component. Compatibility and totals update locally.</p></div><div className="top-actions"><button className="button button-primary" onClick={() => dispatch({ type: 'save-build', name: 'Manual build' })}>Save build</button><button className="button button-quiet" onClick={() => dispatch({ type: 'navigate', page: 'compare' })}>Compare builds</button></div></div><div className="build-grid"><div className="component-list">{['cpu', 'motherboard', 'gpu', 'memory', 'storage', 'psu', 'case', 'cooler'].map((category) => { const item = components[build.components[category]]; return <div className="manual-slot" key={category}><div><span className="component-glyph">{category.slice(0, 3).toUpperCase()}</span><span><small>{category}</small><strong>{item ? item.name : 'Not selected'}</strong><em>{item ? item.spec : 'Choose a component to complete this slot.'}</em></span></div><div className="slot-actions"><button className="replace-button" onClick={() => dispatch({ type: 'open-panel', panel: 'catalog', category })}>{item ? 'Replace' : 'Add'}</button>{item && <button className="remove-button" onClick={() => dispatch({ type: 'remove-component', category })}>Remove</button>}</div></div> })}</div><aside className="build-summary"><div className="summary-top"><span className="summary-label">Estimated total</span><strong>${metrics.total.toLocaleString()}</strong><span className="summary-foot">Mock price / illustrative estimate</span></div><div className="metrics-grid"><Metric label="Estimated system draw" value={metrics.powerWatts ? `${metrics.powerWatts}W` : null} /><Metric label="Installed PSU capacity" value={metrics.installedPsuWatts ? `${metrics.installedPsuWatts}W` : null} /><Metric label="Compatibility" value={formatCompatibilityStatus(compatibility)} /></div><button className="button button-dark button-wide" onClick={() => dispatch({ type: 'open-panel', panel: 'compatibility' })}>Inspect compatibility <span aria-hidden="true">↗</span></button></aside></div></section>
}

function SavedBuilds({ state, dispatch, onDelete, onRetry, onRename, onDuplicate }) {
  const [pendingDelete, setPendingDelete] = useState(null)
  return <section className="flow-section saved-screen"><div className="screen-heading"><div><p className="eyebrow">My builds / Account workspace</p><h2>Keep the builds worth revisiting.</h2><p>Saved builds are stored in your account and available on your signed-in devices.</p></div><button className="button button-primary" style={{ whiteSpace: 'nowrap' }} onClick={() => dispatch({ type: 'navigate', page: 'manual' })}>Create a build <span aria-hidden="true">→</span></button></div>{state.savedError && !state.failedSaveRequest && <div className="empty-state" role="alert"><strong>We could not update your saved builds.</strong><p>{state.savedError}</p><button className="button button-quiet" onClick={onRetry}>Retry</button></div>}{state.savedStatus === 'loading' && <div className="empty-state"><strong>Loading your saved builds…</strong></div>}<div className="saved-list">{state.savedBuilds.map((build) => <article className="saved-item" key={build.id}><div><p className="section-kicker">{build.name}</p><strong>${getBuildMetrics(build).total.toLocaleString()}</strong><span>{Object.keys(build.components).length} components · account saved</span></div><div className="saved-actions"><button className="replace-button" onClick={() => { dispatch({ type: 'load-build', build }); dispatch({ type: 'navigate', page: 'updated' }) }}>Open</button><button className="replace-button" onClick={() => onRename(build)}>Rename</button><button className="replace-button" onClick={() => onDuplicate(build)}>Duplicate</button><button className="remove-button" onClick={() => setPendingDelete(build)}>Delete</button><label className="compare-check"><input type="checkbox" checked={state.compareIds.includes(build.id)} onChange={() => dispatch({ type: 'toggle-compare', id: build.id })} /> Compare</label></div></article>)}{state.savedStatus === 'ready' && state.savedBuilds.length === 0 && <div className="empty-state"><strong>No saved builds yet.</strong><p>Save a recommendation or manual build to see it here.</p></div>}</div>{state.compareIds.length >= 2 && <button className="button button-dark" onClick={() => dispatch({ type: 'navigate', page: 'compare' })}>Compare selected builds <span aria-hidden="true">→</span></button>}{pendingDelete && <PanelFrame eyebrow="Saved build" title="Delete this build?" onClose={() => setPendingDelete(null)}><p>This permanently deletes <strong>{pendingDelete.name}</strong> from your account.</p><div className="top-actions"><button className="button button-primary" onClick={() => { onDelete(pendingDelete.id); setPendingDelete(null) }}>Delete build</button><button className="button button-quiet" onClick={() => setPendingDelete(null)}>Cancel</button></div></PanelFrame>}</section>
}

function DeviceImportPrompt({ count, onImport, onSkip }) {
  return <ModalOverlay><div className="side-panel" role="dialog" aria-modal="true" aria-labelledby="device-import-title"><div className="panel-header"><div><p className="eyebrow">Saved builds / This device</p><h3 id="device-import-title">Import saved builds?</h3></div></div><p>{count} build{count === 1 ? '' : 's'} saved on this device. Import them to your account?</p><div className="top-actions"><button className="button button-primary" onClick={onImport}>Import</button><button className="button button-quiet" onClick={onSkip}>Skip</button></div></div></ModalOverlay>
}

function CompareBuilds({ state, dispatch }) {
  const buildsToCompare = state.savedBuilds.filter((build) => state.compareIds.includes(build.id))
  return <section className="flow-section compare-screen"><div className="screen-heading"><div><p className="eyebrow">Compare / Trade-offs</p><h2>Put the alternatives in the same frame.</h2><p>Select two or three saved builds from My Builds to compare their mock estimates.</p></div><button className="button button-quiet" onClick={() => dispatch({ type: 'navigate', page: 'saved' })}>Choose builds</button></div>{buildsToCompare.length < 2 ? <div className="empty-state"><strong>Select at least two saved builds.</strong><p>Use the Compare checkbox in My Builds, then return here.</p></div> : <div className="comparison-table"><div className="comparison-row comparison-head"><span>Metric</span>{buildsToCompare.map((build) => <strong key={build.id}>{build.name}</strong>)}</div>{[['Estimated total', (build) => `$${getBuildMetrics(build).total.toLocaleString()}`], ['Estimated system draw', (build) => `${getBuildMetrics(build).powerWatts || 'Unavailable'}${getBuildMetrics(build).powerWatts ? 'W' : ''}`], ['Installed PSU capacity', (build) => `${getInstalledPsuWatts(build) || 'Unavailable'}${getInstalledPsuWatts(build) ? 'W' : ''}`], ['Components', (build) => Object.keys(build.components).length]].map(([label, value]) => <div className="comparison-row" key={label}><span>{label}</span>{buildsToCompare.map((build) => <strong key={build.id}>{value(build)}</strong>)}</div>)}</div>}<p className="form-disclaimer">All values are illustrative estimates for the GUI prototype.</p></section>
}

export default App
