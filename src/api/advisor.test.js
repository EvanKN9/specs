import test from 'node:test'
import assert from 'node:assert/strict'
import { mapAdvisorResponse } from './mappers.js'

const component = (category, id) => ({ id, category, manufacturer: 'Test', model_name: `${category} part`, specifications: { tdp_w: 50 }, price: '100.00', currency: 'USD', source_name: 'catalog' })
const recommendation = {
  budget_usd: '1000.00', estimated_total_price_usd: '800.00', workload: 'gaming', score: 0.8,
  scoring_summary: { performance_proxy: 80 }, explanations: { cpu: 'Balanced for the workload.' },
  selected_components: ['cpu', 'gpu', 'motherboard', 'memory', 'storage', 'psu', 'case', 'cpu_cooler'].map((category) => component(category, `${category}-1`)),
  compatibility: { status: 'compatible', component_ids: [], rules: [], explanations: [], missing_specifications: [] },
}

test('maps a compatible advisor envelope into the existing build model', () => {
  const result = mapAdvisorResponse({ status: 'compatible', message: 'Found it.', explanation: 'A balanced build.', explanation_source: 'gemini', recommendation })
  assert.equal(result.status, 'compatible')
  assert.equal(result.explanationSource, 'gemini')
  assert.equal(result.build.estimatedTotalPrice, 800)
  assert.equal(Object.keys(result.build.components).length, 8)
  assert.equal(result.build.compatibility.status, 'compatible')
})

test('preserves unavailable and infeasible responses without inventing a build', () => {
  for (const status of ['unavailable', 'infeasible', 'invalid']) {
    const result = mapAdvisorResponse({ status, message: 'No result.' })
    assert.equal(result.status, status)
    assert.equal(result.build, null)
  }
})

test('rejects an unknown advisor status', () => {
  assert.throws(() => mapAdvisorResponse({ status: 'partial', message: 'No result.' }), /unknown response/)
})
