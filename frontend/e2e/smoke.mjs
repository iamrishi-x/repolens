// Browser end-to-end smoke test: drives headless Chrome over the DevTools protocol (no extra dependencies).
// Run against an ISOLATED stack (empty data dir): it adds a project, edits docs, changes settings and removes the project.
//   BASE_URL=http://127.0.0.1:5175 E2E_REPO=<abs path to backend/tests/fixtures/sample_repo> node e2e/smoke.mjs
import { spawn } from 'node:child_process'
import { mkdtempSync, readdirSync, rmSync, statSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'

const BASE = process.env.BASE_URL ?? 'http://127.0.0.1:5175'
const REPO = process.env.E2E_REPO
const OUT = process.env.E2E_OUT ?? mkdtempSync(path.join(tmpdir(), 'repolens-e2e-'))
const CHROME = process.env.CHROME_PATH ?? 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const PORT = 9333
if (!REPO) throw new Error('Set E2E_REPO to the fixture repository path')

const results = []
const pageErrors = []
const a11y = new Map()
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const check = (name, ok, detail = '') => { results.push({ name, ok: !!ok, detail }); console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? `  (${detail})` : ''}`) }

const profile = mkdtempSync(path.join(tmpdir(), 'repolens-chrome-'))
const chrome = spawn(CHROME, ['--headless=new', `--remote-debugging-port=${PORT}`, `--user-data-dir=${profile}`, '--window-size=1440,960', 'about:blank'], { stdio: 'ignore' })

let ws, seq = 0
const pending = new Map()
function send(method, params = {}) {
  const id = ++seq
  ws.send(JSON.stringify({ id, method, params }))
  return new Promise((resolve, reject) => pending.set(id, { resolve, reject }))
}
async function js(expression) {
  const r = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true })
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description ?? r.exceptionDetails.text)
  return r.result.value
}
async function waitFor(expression, what, timeout = 20000) {
  const end = Date.now() + timeout
  while (Date.now() < end) {
    try { if (await js(`!!(${expression})`)) return true } catch { /* page navigating */ }  // DOM nodes can't be returned by value
    await sleep(200)
  }
  throw new Error(`timed out waiting for ${what}`)
}
const text = () => js('document.body.innerText')
async function goto(p) {
  await send('Page.navigate', { url: BASE + p })
  await waitFor("document.readyState === 'complete' && document.querySelector('#root')?.children.length > 0", `page ${p}`)
  await sleep(400)
}
async function clickText(t, sel = 'button, a') {  // waits up to 5 s for an enabled, visible match (React re-renders async)
  for (let i = 0; i < 25; i++) {
    const ok = await js(`(() => {
      const el = [...document.querySelectorAll(${JSON.stringify(sel)})].find((e) => e.offsetParent !== null && !e.disabled && e.textContent.trim().includes(${JSON.stringify(t)}))
      if (!el) return false; el.click(); return true })()`).catch(() => false)
    if (ok) return true
    await sleep(200)
  }
  return false
}
async function mouseClick(s) {
  // first match whose centre is really on top (not covered by the minimap or controls)
  const r = await js(`(() => { for (const el of document.querySelectorAll(${JSON.stringify(s)})) { const b = el.getBoundingClientRect(); const x = b.x + b.width / 2, y = b.y + b.height / 2; if (el.contains(document.elementFromPoint(x, y))) return { x, y } } return null })()`)
  if (!r) return false
  for (const type of ['mouseMoved', 'mousePressed', 'mouseReleased']) await send('Input.dispatchMouseEvent', { type, x: r.x, y: r.y, button: 'left', clickCount: 1 })
  return true
}
const clickSel = (s) => js(`(() => { const el = document.querySelector(${JSON.stringify(s)}); if (!el) return false; el.click(); return true })()`)
const fill = (s, v) => js(`(() => {
  const el = document.querySelector(${JSON.stringify(s)}); if (!el) return false
  const proto = el instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : el instanceof HTMLSelectElement ? HTMLSelectElement.prototype : HTMLInputElement.prototype
  Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, ${JSON.stringify(v)})
  el.dispatchEvent(new Event(el.tagName === 'SELECT' ? 'change' : 'input', { bubbles: true })); return true })()`)
async function key(k, code, vk) {
  for (const type of ['keyDown', 'keyUp']) await send('Input.dispatchKeyEvent', { type, key: k, code, windowsVirtualKeyCode: vk })
}
async function waitForFile(re, timeout = 20000) {  // a finished download in OUT (Chrome writes *.crdownload first)
  const end = Date.now() + timeout
  while (Date.now() < end) {
    const hit = readdirSync(OUT).find((n) => re.test(n) && !n.endsWith('.crdownload'))
    if (hit && statSync(path.join(OUT, hit)).size > 0) return { name: hit, size: statSync(path.join(OUT, hit)).size }
    await sleep(250)
  }
  return null
}
const toast = (t) => waitFor(`[...document.querySelectorAll('.toast')].some((e) => e.textContent.includes(${JSON.stringify(t)}))`, `toast "${t}"`)
async function shot(name) {
  const { data } = await send('Page.captureScreenshot', { format: 'png' })
  writeFileSync(path.join(OUT, `${name}.png`), Buffer.from(data, 'base64'))
}
async function audit(page) {  // controls without an accessible name, visible error states
  const issues = await js(`[...document.querySelectorAll('button, a[href], input, select, textarea')]
    .filter((e) => e.offsetParent !== null && e.type !== 'hidden')
    .filter((e) => !(e.getAttribute('aria-label') || e.getAttribute('aria-labelledby') || e.title || e.textContent.trim() || e.labels?.length || e.querySelector('img[alt]')))
    .map((e) => e.outerHTML.slice(0, 120))`)
  if (issues.length) a11y.set(page, issues)
  const errs = await js(`[...document.querySelectorAll('.alert.error, .mermaid-error')].map((e) => e.textContent.slice(0, 160))`)
  check(`${page}: no error states rendered`, errs.length === 0, errs.join(' | '))
}

async function main() {
  for (let i = 0; i < 50; i++) { try { await fetch(`http://127.0.0.1:${PORT}/json/version`); break } catch { await sleep(200) } }
  const target = await (await fetch(`http://127.0.0.1:${PORT}/json/new?about:blank`, { method: 'PUT' })).json()
  ws = new WebSocket(target.webSocketDebuggerUrl)
  await new Promise((r) => ws.addEventListener('open', r))
  ws.addEventListener('message', (m) => {
    const msg = JSON.parse(m.data)
    if (msg.id && pending.has(msg.id)) { const p = pending.get(msg.id); pending.delete(msg.id); msg.error ? p.reject(new Error(msg.error.message)) : p.resolve(msg.result) }
    else if (msg.method === 'Runtime.exceptionThrown') pageErrors.push(msg.params.exceptionDetails.exception?.description ?? msg.params.exceptionDetails.text)
    else if (msg.method === 'Runtime.consoleAPICalled' && msg.params.type === 'error') pageErrors.push(msg.params.args.map((a) => a.value ?? a.description).join(' '))
    else if (msg.method === 'Log.entryAdded' && msg.params.entry.level === 'error') pageErrors.push(`${msg.params.entry.text} ${msg.params.entry.url ?? ''}`)
    else if (msg.method === 'Page.javascriptDialogOpening') send('Page.handleJavaScriptDialog', { accept: true })  // confirm() dialogs
  })
  await Promise.all([send('Page.enable'), send('Runtime.enable'), send('Log.enable')])
  // downloads are a browser-level setting in headless Chrome (Page.setDownloadBehavior is ignored there)
  const { webSocketDebuggerUrl } = await (await fetch(`http://127.0.0.1:${PORT}/json/version`)).json()
  const browserWs = new WebSocket(webSocketDebuggerUrl)
  await new Promise((r) => browserWs.addEventListener('open', r))
  await new Promise((r) => {
    browserWs.addEventListener('message', r, { once: true })
    browserWs.send(JSON.stringify({ id: 1, method: 'Browser.setDownloadBehavior', params: { behavior: 'allow', downloadPath: OUT } }))
  })
  browserWs.close()

  // 1. empty workspace onboarding
  await goto('/')
  check('empty workspace shows onboarding', (await text()).includes('Welcome to RepoLens'))
  await audit('onboarding')

  // 2. add repository through the form, analysis runs in the background
  await clickText('Add repository')
  await waitFor("location.pathname === '/projects/new'", 'add repository page')
  await waitFor("document.querySelector('#repo-path')", 'path input')
  await fill('#repo-path', REPO)
  check('add form submits', await clickText('Add and analyze'))
  await waitFor("location.pathname === '/'", 'redirect to dashboard')
  await waitFor("document.querySelector('.project-card .status')?.textContent === 'Analyzed'", 'analysis to finish', 60000)
  await waitFor("[...document.querySelectorAll('.stat')].some((s) => s.textContent.includes('API endpoints'))", 'KPI cards')
  const endpoints = await js(`[...document.querySelectorAll('.stat')].find((s) => s.textContent.includes('API endpoints'))?.querySelector('.stat-value')?.textContent`)
  check('dashboard KPI shows real endpoint count', endpoints === '4', `got ${endpoints}`)
  check('recent activity lists the analysis', (await text()).includes('Analysis completed'))
  check('architecture preview renders', await waitFor("document.querySelector('.preview .mermaid svg')", 'preview svg').catch(() => false))
  await shot('dashboard'); await audit('dashboard')

  // 3. every route renders
  for (const p of ['/architecture', '/modules', '/dependencies', '/api-explorer', '/flows', '/files', '/docs', '/ask', '/impact', '/insights', '/settings/ai', '/settings/general', '/projects', '/neo4j', '/neo4j/schema', '/neo4j/browser', '/neo4j/cypher', '/knowledge-graph', '/migration']) {
    await goto(p)
    await waitFor("document.querySelector('.page-head h1')", `${p} header`)
    await sleep(600)
    await audit(p); await shot(p.slice(1).replace(/\//g, '-'))
  }
  await goto('/neo4j')
  check('neo4j unavailable is reported, app keeps working', /not configured|Not connected/i.test(await text()))
  await goto('/no-such-page')
  check('unknown route shows not-found', (await text()).includes('Page not found'))

  // 4. architecture graph interaction
  await goto('/architecture')
  await waitFor("document.querySelectorAll('.react-flow__node').length > 0", 'graph nodes')
  await mouseClick('.react-flow__node')
  // case-insensitive: the "Incoming" heading is uppercased by CSS and innerText reflects that
  check('selecting a node opens the inspector', await waitFor("/incoming/i.test(document.querySelector('.pane-right')?.innerText ?? '')", 'inspector').catch(() => false))
  await clickText('Components')
  check('components view draws file-level nodes', await waitFor("document.querySelectorAll('.react-flow__node').length >= 5", 'component nodes').catch(() => false))
  // capture what the app hands to the browser's download: headless Chrome may not write it to disk
  await js(`window.__downloads = []; const click = HTMLAnchorElement.prototype.click
    HTMLAnchorElement.prototype.click = function () {
      if (this.download) fetch(this.href).then((r) => r.blob()).then((b) => window.__downloads.push({ name: this.download, size: b.size, type: b.type }))
      return click.call(this) }`)
  await clickText('PNG')
  await waitFor('window.__downloads.length > 0', 'png download', 30000).catch(() => {})
  const png = await js('window.__downloads[0]')
  check('graph exports a PNG file', png && /-architecture-components.png$/.test(png.name) && png.type === 'image/png' && png.size > 2000,
    png ? `${png.name}, ${png.type}, ${png.size} bytes` : (await js("[...document.querySelectorAll('.toast')].map((t) => t.textContent).join(' | ')")) || 'no download')
  await clickText('Mermaid')
  check('mermaid view renders an SVG', await waitFor("document.querySelector('.pane-center .mermaid svg')", 'mermaid svg').catch(() => false))

  // 5. global search
  await goto('/')
  await fill('.search input', 'items')
  await waitFor("document.querySelectorAll('.search-results button').length > 1", 'search results')
  await js("document.querySelector('.search input').focus()")
  await key('ArrowDown', 'ArrowDown', 40)
  check('search: arrow key moves the active option', await waitFor("document.querySelector('.search input').getAttribute('aria-activedescendant') === 'search-opt-1'", 'active option').catch(() => false))
  await key('Enter', 'Enter', 13)
  check('search result navigates (Enter)', await waitFor("location.pathname === '/api-explorer' || location.pathname === '/files'", 'navigation').catch(() => false))

  // 6. API explorer -> execution flow
  await goto('/api-explorer')
  await waitFor("document.querySelector('tbody tr')", 'endpoint rows')
  const firstMethod = () => js("document.querySelector('tbody tr .method')?.textContent")
  await clickText('Method', 'th button')
  const asc = await firstMethod()
  await clickText('Method', 'th button')
  const desc = await firstMethod()
  check('table sorts by column, both directions', asc === 'GET' && desc === 'POST', `${asc} then ${desc}`)
  await js(`[...document.querySelectorAll('tbody tr')].find((r) => r.textContent.includes('/api/items') && r.textContent.includes('GET'))?.click()`)
  await waitFor("document.querySelector('.drawer')", 'endpoint drawer')
  check('drawer shows AST handler', (await js("document.querySelector('.drawer').innerText")).includes('list_items'))
  await clickText('Execution flow')
  await waitFor("location.pathname === '/flows'", 'flows page')
  check('flow graph traces to the data store', await waitFor("document.querySelector('.steps')?.innerText.includes('SQLite')", 'flow steps').catch(() => false))

  // 7. files
  await goto('/files?path=api%2Fapp%2Fmodels.py')
  check('file detail shows symbols', await waitFor("document.querySelector('.detail-panel')?.innerText.includes('NewItem')", 'symbols').catch(() => false))

  // 8. documentation studio
  await goto('/docs')
  await clickText('Generate all')
  await waitFor("document.querySelectorAll('.doc-card').length >= 8", 'doc cards', 60000)
  check('8+ documents generated', true)
  await goto('/docs/README.md')
  await waitFor("document.querySelector('textarea.editor')?.value.length > 100", 'editor')
  const draft = await js("document.querySelector('textarea.editor').value")
  await fill('textarea.editor', draft + '\nQA edit marker\n')
  check('unsaved indicator appears', await waitFor("document.body.innerText.includes('unsaved')", 'unsaved').catch(() => false))
  check('preview updates live', await waitFor("document.querySelector('.preview-pane')?.innerText.includes('QA edit marker')", 'preview').catch(() => false))
  await clickText('Save'); await toast('Saved README.md')
  await goto('/docs/README.md')
  check('edit persisted after reload', await waitFor("document.querySelector('textarea.editor')?.value.includes('QA edit marker')", 'persisted edit').catch(() => false))
  await fill('select[aria-label="Section to regenerate"]', 'Overview')
  await clickText('Regenerate section'); await toast('Section "Overview" regenerated')
  check('section regeneration works', true)
  const zip = await js("fetch(document.querySelector('a.button[href*=\"export\"]').href).then((r) => r.headers.get('content-type'))")
  check('export all returns a zip', zip === 'application/zip', zip)
  await clickText('Export all') // download link: just must not error
  await goto('/docs')
  await clickText('Regenerate all'); await toast('Documentation generated')  // confirm() about edits is accepted
  check('regenerate all (with edit warning) works', true)

  // 9. ask your code (mock)
  await goto('/ask')
  await clickText('Where are HTTP routes defined?')
  check('chat answers with sources', await waitFor("document.querySelectorAll('.msg.assistant .source').length > 0", 'chat sources').catch(() => false))
  check('mock mode is labelled', (await text()).includes('Mock mode'))
  await goto('/ask')
  check('chat history survives a reload', await waitFor("document.querySelectorAll('.msg.assistant .source').length > 0", 'restored chat').catch(() => false))

  // 10. impact
  await goto('/impact')
  await fill('input[aria-label="Target"]', 'api/app/repositories/item_repository.py')
  await clickText('Analyze impact')
  check('impact finds affected endpoint', await waitFor("document.body.innerText.includes('Affected endpoints') && document.body.innerText.includes('/api/items')", 'impact').catch(() => false))

  // 11. settings
  await goto('/settings/ai')
  await clickText('Test connection')
  check('test connection reports mock', await waitFor("document.body.innerText.includes('Mock provider active')", 'test result').catch(() => false))
  await clickText('Save'); await toast('AI provider settings saved')
  check('AI settings save', true)
  await goto('/settings/general')
  await waitFor("document.querySelector('textarea')", 'general form')
  await fill('textarea', 'qa_ignored')
  await clickText('Save'); await toast('Settings saved')
  check('general settings save', true)

  // 12. projects: re-analyze, then remove (metadata only)
  await goto('/projects')
  await clickText('Re-analyze')
  await waitFor("fetch('/api/projects').then((r) => r.json()).then((ps) => ps.length && ps.every((p) => p.analysis_status === 'completed'))", 're-analysis', 60000).catch(() => {})
  await waitFor("document.querySelector('tbody .status')?.textContent === 'Analyzed'", 'status cell', 10000).catch(() => {})
  check('re-analyze completes', (await js("document.querySelector('tbody .status')?.textContent")) === 'Analyzed')
  await sleep(1500)  // let the UI finish loading the new analysis, as a person would
  await clickText('Remove')
  check('remove returns to empty state', await waitFor("document.body.innerText.includes('No projects yet')", 'empty projects').catch(() => false))

  // 12b. light theme toggle persists
  await goto('/')
  const before = await js('document.documentElement.dataset.theme')
  await clickSel('[data-theme-toggle]')
  const after = await js('document.documentElement.dataset.theme')
  check('theme toggle switches theme', before !== after && ['light', 'dark'].includes(after), `${before} -> ${after}`)
  await goto('/settings/general')
  check('theme persists after reload', (await js('document.documentElement.dataset.theme')) === after)
  await shot(`theme-${after}`)
  await clickSel('[data-theme-toggle]')

  // 13. mobile layout: drawer navigation
  await send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 1, mobile: true })
  await goto('/')
  check('mobile: no horizontal overflow', await js('document.documentElement.scrollWidth <= window.innerWidth + 1'))
  await clickSel('.menu-btn')
  check('mobile: menu opens the drawer', await waitFor("document.querySelector('.sidebar.open')", 'drawer').catch(() => false))
  await shot('mobile-drawer')
}

main()
  .catch((e) => check('run completed', false, e.message))
  .finally(async () => {
    for (const [page, items] of a11y) check(`${page}: every control has an accessible name`, false, items.slice(0, 3).join(' || '))
    const errors = pageErrors.filter((e) => !/favicon/.test(e))
    check('no console errors or uncaught exceptions', errors.length === 0, errors.slice(0, 5).join(' || '))
    const failed = results.filter((r) => !r.ok).length
    console.log(`\n${results.length - failed}/${results.length} checks passed. Screenshots: ${OUT}`)
    try { ws?.close() } catch { /* ignore */ }
    chrome.kill()
    await sleep(500)
    try { rmSync(profile, { recursive: true, force: true }) } catch { /* chrome may still hold files */ }
    process.exit(failed ? 1 : 0)
  })
