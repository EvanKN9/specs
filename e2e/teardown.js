import { mkdir, readdir, writeFile } from 'node:fs/promises'

export default async function teardown() {
  await mkdir('e2e-artifacts', { recursive: true })
  const names = (await readdir('e2e-artifacts')).filter(name => /^[\w.-]+\.png$/.test(name)).sort()
  const cards = names.map(name => {
    const match = name.match(/-(390|768|1280|mobile|tablet|desktop)\.png$/)
    const viewport = { mobile: '390', tablet: '768', desktop: '1280' }[match?.[1]] || match?.[1] || 'unknown'
    return `<article><h2>${name.replace(/\.png$/, '')}</h2><p>Viewport: ${viewport}px</p><img loading="lazy" src="${name}" alt="${name}"></article>`
  }).join('\n')
  await writeFile('e2e-artifacts/index.html', `<!doctype html><html lang="en"><meta charset="utf-8"><title>SPECS browser checks</title><style>body{font-family:system-ui;margin:2rem;background:#edf0ed;color:#172024}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:1rem}article{padding:1rem;background:white}h2{font-size:1rem}img{width:100%;height:auto}</style><h1>SPECS browser checks</h1><p>frontend-* images use a mocked account and API. live-* images use the test account. Account fields are masked.</p><main>${cards}</main></html>`)
}
