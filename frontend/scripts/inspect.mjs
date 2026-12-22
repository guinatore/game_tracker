/*
Click through the frontend in a headless browser and report what broke.

    npm run inspect                            # the dev frontend, http://localhost:5173/
    npm run inspect -- http://localhost:8765/  # the prod one

Drives the installed Edge (or Chrome) through the DevTools protocol, with Node's
built-in WebSocket. Each step clicks an element at its centre, as a mouse does,
and reports which element got the click: an overlay or a mispositioned element
shows up as "NOT the clicked element". Also lists the page's JS exceptions,
console errors and Vue warnings.

Needs the backend: the page fetches its data from /api. Checked first, so a
backend that isn't running is one clear message, not a 500 on every request (the
dev frontend's proxy answers 500 when it can't reach the backend).

Exits with 1 if a step's element is missing or covered, or the page logged an
error or warning; with 2 if it couldn't run (no browser, no backend). Uses a new
empty browser profile, deleted at the end: no cookies or storage from your own
browser, so the palette and mode are the defaults.
*/

import { spawn } from 'node:child_process'
import { existsSync, mkdtempSync, readFileSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'

const URL_TO_OPEN = process.argv[2] ?? 'http://localhost:5173/'

// The steps, in order. `wait`: ms to let the page settle (fetches, charts), 600 by
// default. With the 3 s after loading, the waits are most of the run: 12.1 s of the
// 13 s it took on 2026-12-12. A step added costs its wait.
// The settings first: the dashboard then draws its charts in the other mode and
// palette, on today's data. The filters last, as the other periods can be empty.
const STEPS = [
  { label: 'sidebar Dashboard', selector: 'a[href="#/dashboard"]', wait: 1500 },
  { label: 'sidebar Settings', selector: 'a[href="#/settings"]' },
  { label: 'colour mode option', selector: '.color-mode__option:not(.is-selected)' },
  { label: 'palette option', selector: '.palette:not(.is-selected)' },
  { label: 'sidebar Dashboard', selector: 'a[href="#/dashboard"]', wait: 1500 },
  { label: 'period option', selector: '[aria-label="Time period"] .segmented__option:not(.is-selected)' },
  { label: 'bucket option', selector: '[aria-label="Group by"] .segmented__option:not(.is-selected)' },
  { label: 'grouping', selector: 'button[popovertarget="breakdown"]' },
  { label: 'grouping option', selector: '#breakdown .dropdown__option:not(:has(:checked))' },
  { label: 'app filter', selector: 'button[popovertarget="app-picker"]' },
  { label: 'app filter app', selector: '#app-picker .app-picker__row:not(.app-picker__tag)' },
  { label: 'sidebar Timeline', selector: 'a[href="#/timeline"]', wait: 1500 },
  { label: 'previous day', selector: '.day-picker__step', wait: 1000 },
  { label: 'sidebar Apps', selector: 'a[href="#/apps"]' },
  { label: 'sidebar Tags', selector: 'a[href="#/tags"]' },
  { label: 'sidebar Live', selector: 'a[href="#/"]' },
]

const BROWSERS = [
  'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
  'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
]

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

// The same request as the Live page, through the same origin as the page.
const backendCheck = new URL('/api/ongoing', URL_TO_OPEN).href
try {
  const response = await fetch(backendCheck)
  if (!response.ok) throw new Error(`status ${response.status}`)
} catch (error) {
  console.error(
    `The backend doesn't answer at ${backendCheck} (${error.cause?.code ?? error.message}).\n` +
      'For the dev frontend, start it: python -m backend.server --dev',
  )
  process.exit(2)
}

const browserPath = BROWSERS.find((candidate) => existsSync(candidate))
if (!browserPath) {
  console.error(`No Edge or Chrome found in:\n${BROWSERS.join('\n')}`)
  process.exit(2)
}

const profile = mkdtempSync(path.join(tmpdir(), 'game-tracker-inspect-'))
// Port 0: the browser takes a free port and writes it to DevToolsActivePort.
const browser = spawn(
  browserPath,
  ['--headless=new', '--remote-debugging-port=0', `--user-data-dir=${profile}`, '--window-size=1400,1000', 'about:blank'],
  { stdio: 'ignore' },
)

const browserExited = new Promise((resolve) => browser.once('exit', resolve))

/*
Close the browser and delete its profile. Edge runs as a dozen processes: killing
the one we spawned leaves the others running, holding the profile's files.
Browser.close shuts them all down; kill() is the fallback.
*/
async function cleanUp(port) {
  if (port) {
    try {
      const { webSocketDebuggerUrl } = await (await fetch(`http://127.0.0.1:${port}/json/version`)).json()
      const browserSocket = new WebSocket(webSocketDebuggerUrl)
      await new Promise((resolve) => browserSocket.addEventListener('open', resolve))
      browserSocket.send(JSON.stringify({ id: 1, method: 'Browser.close' }))
    } catch {}
  }
  await Promise.race([browserExited, sleep(5000)])
  browser.kill()
  // The last child processes release the profile's files a moment after the main one exits.
  for (let attempt = 0; attempt < 10; attempt++) {
    try {
      rmSync(profile, { recursive: true, force: true })
      return
    } catch {
      await sleep(300)
    }
  }
  console.error(`Could not delete the temporary profile: ${profile}`)
}

let port
for (let attempt = 0; attempt < 50 && !port; attempt++) {
  await sleep(200)
  try {
    port = readFileSync(path.join(profile, 'DevToolsActivePort'), 'utf8').split('\n')[0]
  } catch {}
}
if (!port) {
  console.error('The browser did not open its DevTools port')
  await cleanUp()
  process.exit(2)
}

const targets = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()
const socket = new WebSocket(targets.find((target) => target.type === 'page').webSocketDebuggerUrl)
await new Promise((resolve) => socket.addEventListener('open', resolve))

let nextId = 1
const pending = new Map()
const problems = []

socket.addEventListener('message', ({ data }) => {
  const message = JSON.parse(data)
  if (message.id && pending.has(message.id)) {
    pending.get(message.id)(message)
    pending.delete(message.id)
    return
  }
  const { method, params } = message
  if (method === 'Runtime.exceptionThrown') {
    const details = params.exceptionDetails
    problems.push(`exception: ${details.exception?.description ?? details.text}`)
  }
  if (method === 'Runtime.consoleAPICalled' && ['error', 'warning'].includes(params.type)) {
    problems.push(`console.${params.type}: ${params.args.map((arg) => arg.value ?? arg.description).join(' ')}`)
  }
  // An app without an icon answers 404 (docs/apps.md): the Apps page lists them all.
  const isMissingIcon = params?.entry?.url?.endsWith('/icon') && params.entry.text.includes('404')
  if (method === 'Log.entryAdded' && params.entry.level === 'error' && !isMissingIcon) {
    problems.push(`browser: ${params.entry.text} ${params.entry.url ?? ''}`)
  }
})

function send(method, params = {}) {
  return new Promise((resolve) => {
    const id = nextId++
    pending.set(id, resolve)
    socket.send(JSON.stringify({ id, method, params }))
  })
}

async function evaluate(expression) {
  const response = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true })
  return response.result?.result?.value
}

// What a step's element looks like at its centre, and the page's state after the click.
const LOCATE = (selector) => `(() => {
  const element = document.querySelector(${JSON.stringify(selector)})
  if (!element) return null
  const box = element.getBoundingClientRect()
  const x = box.left + box.width / 2
  const y = box.top + box.height / 2
  const onTop = document.elementFromPoint(x, y)
  const describe = (node) => !node ? 'nothing'
    : node.tagName.toLowerCase() + (typeof node.className === 'string' && node.className.trim()
      ? '.' + node.className.trim().split(/\\s+/).join('.') : '')
  return { x, y, onTop: describe(onTop), reaches: element === onTop || element.contains(onTop) }
})()`

const STATE = `[
  location.hash || '#/',
  'mode: ' + (document.documentElement.dataset.theme ?? '-'),
  'selected: ' + ([...document.querySelectorAll('.is-selected')].map((node) => node.textContent.trim().slice(0, 20)).join(', ') || '-'),
  'charts: ' + document.querySelectorAll('canvas').length,
].join(' | ')`

let failedSteps = 0

try {
  await send('Runtime.enable')
  await send('Log.enable')
  await send('Page.enable')
  await send('Page.navigate', { url: URL_TO_OPEN })
  await sleep(3000)
  console.log(`Opened ${await evaluate('location.href')} in ${path.basename(browserPath)}`)
  console.log(`  ${await evaluate(STATE)}\n`)

  for (const step of STEPS) {
    const found = await evaluate(LOCATE(step.selector))
    if (!found) {
      console.log(`✗ ${step.label}: no ${step.selector} on the page`)
      failedSteps++
      continue
    }
    for (const type of ['mousePressed', 'mouseReleased']) {
      await send('Input.dispatchMouseEvent', { type, x: found.x, y: found.y, button: 'left', clickCount: 1 })
    }
    await sleep(step.wait ?? 600)
    const mark = found.reaches ? '✓' : '✗'
    const covered = found.reaches ? '' : `, but ${found.onTop} is on top: NOT the clicked element`
    if (!found.reaches) failedSteps++
    console.log(`${mark} ${step.label}${covered}\n  ${await evaluate(STATE)}`)
  }
} finally {
  socket.close()
  await cleanUp(port)
}

if (problems.length) {
  console.log(`\n${problems.length} JS problem(s):\n${problems.join('\n')}`)
} else {
  console.log('\nNo JS error or warning.')
}
process.exit(problems.length || failedSteps ? 1 : 0)
