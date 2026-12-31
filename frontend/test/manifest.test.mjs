import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import { Script } from 'node:vm'
import * as vue from 'vue'
import { generalLogPathRelation, pathUtils } from '../src/features/script/paths.ts'

const root = new URL('../../src/auto_mas_general_adapter/ui/', import.meta.url)
const { pages, bindings } = JSON.parse(readFileSync(new URL('manifest.json', root), 'utf8'))

for (const surface of ['script', 'user', 'plan']) {
  test('loads ' + surface + ' from its declared panel binding', () => {
    const binding = bindings.find(entry => entry.surface === surface)
    if (surface === 'plan') assert.equal(binding.planType, 'UniversalPlanConfig')
    else assert.equal(binding.scriptType, 'General')
    const { web } = pages[binding.page]
    assert.equal(web.panelApi, 2)
    const js = readFileSync(new URL(web.entry, root), 'utf8')
    const sandbox = {
      __AUTO_MAS_HOST__: {
        vue,
        host: {},
        blocks: {},
        controls: {},
        ui: {},
        antd: {},
        icons: {},
        vueI18n: {},
        vuedraggable: {},
      },
    }
    new Script(js, { filename: web.entry }).runInNewContext(sandbox)
    assert.equal(typeof sandbox.__AUTO_MAS_PLUGIN_MODULE__.setup, 'function')
    for (const style of web.styles) {
      assert.ok(readFileSync(new URL(style, root), 'utf8').trim())
    }
  })
}

test('only moves log files inside the script root', () => {
  const base = 'D:/Games/Old'
  for (const external of [
    '//filesrv/profile/local/logs/run.log',
    String.raw`\\filesrv\profile\local\logs\run.log`,
    'C:/Profiles/Local/logs/run.log',
    'D:/Games/OldBackup/run.log',
  ])
    assert.equal(generalLogPathRelation(base, external), '')
  assert.equal(generalLogPathRelation(base, 'd:\\Games\\Old\\logs\\run.log'), 'logs/run.log')
  assert.equal(generalLogPathRelation(base, 'logs/run.log'), 'logs/run.log')
  assert.equal(generalLogPathRelation('/Apps/Old', '/apps/Old/logs/run.log'), '')
  assert.equal(pathUtils.resolvePath('/Apps/New', 'logs/run.log'), '/Apps/New/logs/run.log')
})

import { createDraftSync } from '../src/features/script/draftSync.ts'

test('an earlier save cannot revert a queued field or an uncommitted input', () => {
  const local = { script: { path: null, timeout: 0, args: '' } }
  const sync = createDraftSync(local)
  sync.read({ script: { path: 'old', timeout: 20, args: '--original' } })
  const path = [{ group: 'script', field: 'path', value: 'new/' }]
  const timeout = [{ group: 'script', field: 'timeout', value: 0 }]
  sync.begin(path)
  sync.begin(timeout)
  local.script.args = ''
  const first = { script: { path: 'new', timeout: 20, args: '--original' } }
  sync.read(first)
  assert.deepEqual(local.script, { path: 'new/', timeout: 0, args: '' })
  sync.read(first, path)
  sync.finish(path)
  assert.deepEqual(local.script, { path: 'new', timeout: 0, args: '' })
  assert.deepEqual(sync.unsaved(), [{ group: 'script', field: 'args', value: '' }])
  // A failed field remains a candidate for the next checkpoint.
  sync.finish(timeout)
  assert.deepEqual(sync.unsaved(), [...timeout, { group: 'script', field: 'args', value: '' }])
})

test('only the latest request can apply a normalized value after toggling back', () => {
  const local = { script: { path: null } }
  const sync = createDraftSync(local)
  sync.read({ script: { path: 'old' } })
  const change = value => [{ group: 'script', field: 'path', value }]
  const first = change('new/'),
    second = change('other'),
    last = change('new/')
  for (const item of [first, second, last]) sync.begin(item)
  for (const item of [first, second]) {
    sync.read({ script: { path: 'intermediate' } }, item)
    sync.finish(item)
    assert.equal(local.script.path, 'new/')
  }
  sync.read({ script: { path: 'new' } }, last)
  sync.finish(last)
  assert.equal(local.script.path, 'new')
  assert.deepEqual(sync.unsaved(), [])
})

import { readPreview } from '../src/features/script/logPreview.ts'

test('portal styles do not require the editor root and each locale contains all panel keys', () => {
  const keys = new Set()
  for (const surface of ['script', 'user', 'plan']) {
    const web = pages[surface].web
    const source = readFileSync(new URL(web.entry, root), 'utf8')
    assert.doesNotMatch(source, /\bcore\.(?:edit|plan|scheduler|common)\./)
    for (const key of source.match(/plugins\.general_adapter\.panel\.[\w.]+/g) || []) {
      if (!key.endsWith('.')) keys.add(key)
    }
    for (const name of web.styles) {
      const styles = readFileSync(new URL(name, root), 'utf8')
      assert.doesNotMatch(styles, /@scope\s*\(\.mas-plugin-root/)
      if (surface === 'script') {
        assert.match(styles, /\.docs-body\[data-v-/)
        assert.match(styles, /\.debug-body\[data-v-/)
      }
    }
  }
  for (const language of ['zh-CN', 'zh-TW', 'en-US', 'ja-JP', 'de-DE', 'sv-SE']) {
    const messages = JSON.parse(
      readFileSync(new URL('../i18n/' + language + '.json', root), 'utf8')
    )
    for (const key of keys) assert.ok(messages[key], language + ' missing ' + key)
  }
})

test('preview reads head or tail from a user-selected file without any host request', async () => {
  const file = new Blob(['\uFEFF第一行\r\n\r\n第三行\r\n末行\r\n'])
  assert.deepEqual((await readPreview(file, 'head', 3)).lines, ['第一行', '第三行'])
  assert.deepEqual((await readPreview(file, 'tail', 2)).lines, ['第三行', '末行'])
  assert.deepEqual((await readPreview(file, 'tail', -1)).lines, ['第一行', '', '第三行', '末行'])
  const boundary = 'x'.repeat(512 * 1024)
  assert.deepEqual((await readPreview(new Blob(['first\n', boundary]), 'tail', 1)).lines, [
    boundary,
  ])
  assert.deepEqual((await readPreview(new Blob([boundary, '\nlast']), 'head', 1)).lines, [boundary])
  const long = new Blob(['first\n', 'a'.repeat(600000), '\nlast'])
  assert.deepEqual(await readPreview(long, 'tail', 500), { lines: ['last'], truncated: true })
  assert.deepEqual(await readPreview(long, 'head', 100), { lines: ['first'], truncated: true })
  await assert.rejects(readPreview(new Blob(['z'.repeat(600000)]), 'tail', 10), RangeError)
  assert.equal((await readPreview(new Blob(['X\n'.repeat(5200)]), 'tail', -1)).lines.length, 5000)
})

test('zero and cleared line counts never select the entire log', async () => {
  const file = new Blob(['first\nlast'])
  for (const mode of ['head', 'tail']) {
    for (const count of [0, null]) {
      assert.deepEqual(await readPreview(file, mode, count), { lines: [], truncated: true })
    }
    assert.deepEqual((await readPreview(file, mode, -1)).lines, ['first', 'last'])
  }
})

test('mixed encodings only fall back for the affected lines', async () => {
  const legacy = new Uint8Array([0xd6, 0xd0, 0xce, 0xc4]) // 中文，GB18030
  const file = new Blob(['\uFEFF首行🌙\r\n', legacy, '\n末行\r', legacy, '\n'])
  assert.deepEqual((await readPreview(file, 'head', 3)).lines, ['首行🌙', '中文', '末行'])
  assert.deepEqual((await readPreview(file, 'tail', 3)).lines, ['中文', '末行', '中文'])
})

test('the script panel loads pre-rendered help separately with working anchors', () => {
  const script = readFileSync(new URL('script.js', root), 'utf8')
  for (const topic of ['split', 'regex', 'expression', 'multiline']) {
    const { html, toc } = JSON.parse(readFileSync(new URL('help-' + topic + '.json', root), 'utf8'))
    assert.ok(toc.length > 0)
    assert.equal(new Set(toc.map(item => item.id)).size, toc.length)
    for (const { id, level } of toc) {
      assert.ok(html.includes('<h' + level + ' id="' + id + '">'))
    }
    assert.ok(!script.includes(html.slice(0, 100)))
  }
})
