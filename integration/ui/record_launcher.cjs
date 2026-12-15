// node integration/ui/record_launcher.cjs <output-dir>
// Requires the built launcher/dist, rustc, and Playwright with Chromium headless shell.
// All browser requests are intercepted. The only native bridge is an in-memory test double.
const assert = require('node:assert/strict')
const { execFileSync } = require('node:child_process')
const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')
const { chromium } = require('playwright')

const launcher = path.resolve(__dirname, '../../launcher')
const dist = path.join(launcher, 'dist')
assert.ok(process.argv[2], 'Usage: node integration/ui/record_launcher.cjs <output-dir>')
const out = path.resolve(process.argv[2])
const report = { platform: process.platform, samples: [], frames: [] }

function settingsDefinitions() {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'launcher-settings-'))
  try {
    const exe = path.join(tmp, process.platform === 'win32' ? 'settings.exe' : 'settings')
    execFileSync('rustc', ['--edition=2024', path.join(__dirname, 'launcher_settings.rs'), '-o', exe], {
      cwd: tmp,
    })
    const output = execFileSync(exe, [], { encoding: 'utf8' })
    return output
      .trimEnd()
      .split(/\r?\n/)
      .map((line) => {
        const [key, label, description, advanced, launchOnly, detail, ...choices] = line.split('\t')
        return {
          key,
          label,
          description,
          advanced: advanced === '1',
          launchOnly: launchOnly === '1',
          defaultDetail: detail || null,
          choices,
        }
      })
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true })
  }
}

// Keep the in-memory launch preset complete when Rust adds a new option.
const launch = {
  console: 'series-s',
  resolution: 'default',
  skipIntro: true,
  streamBudget: null,
  cardBudget: null,
  keptMipsMb: null,
  ultimateEdition: false,
  viceCityPack: false,
  dlssPreset: 'default',
  dlssInt8: 'off',
  rt: 'hardware',
  mipBias: null,
  subrenderWorkers: 0,
  lazyPipelines: false,
  prepareMode: 'full',
  perfOverlay: false,
  hidePipelineBanner: false,
  autoMinimize: true,
  gameLanguage: 'auto',
  ultrawide: false,
  disableNativeMods: false,
  allowTearing: true,
  vsync: false,
  asyncCompute: true,
  weatherFix: false,
  rainFix: false,
  gpuCrashDiagnostics: false,
  dsInput: 'auto',
  dsTriggers: true,
  dsTriggerStrength: 'strong',
  dsLightbar: 'dynamic',
  dsHaptics: true,
  dstorageCacheGb: null,
  useMfgUnlocker: true,
  mfgUnlocker: '',
}
const config = fs.readFileSync(path.join(launcher, 'src-tauri/src/config.rs'), 'utf8')
const options = config.split('pub struct LaunchOptions {')[1].split('}')[0]
const launchFields = [...options.matchAll(/pub (\w+):/g)].map((match) =>
  match[1].replace(/_([a-z])/g, (_, letter) => letter.toUpperCase()),
)
assert.deepEqual(Object.keys(launch).sort(), launchFields.sort(), 'Update the test launch preset')
const definitions = settingsDefinitions()
const paths = {
  gameDir: 'D:\\Games\\Game',
  larpExe: 'D:\\VODKA\\vodka.exe',
  cacheDir: 'D:\\VODKA\\cache',
  dataDir: 'D:\\VODKA\\data',
  shaderReplace: '',
  bindings: '',
  modsDir: '',
}
const source = fs.readFileSync(path.join(launcher, 'src-tauri/src/bindings.rs'), 'utf8')
const keys = Object.fromEntries(
  [...source.matchAll(/\("(\w+)", &(\[.*?\])\[\.\.\]\)/g)].map((v) => [v[1], JSON.parse(v[2])]),
)
const singleKeyActions = [
  ...source
    .split('pub const SINGLE_KEY_ACTIONS')[1]
    .split('];')[0]
    .matchAll(/"(\w+)"/g),
].map((v) => v[1])
const boot = {
  systemLanguage: 'zh-CN',
  appVersion: JSON.parse(fs.readFileSync(path.join(launcher, 'package.json'), 'utf8')).version,
  firstRun: false,
  startupStatus: null,
  platform: {
    updateMode: 'automatic', archive: 'vodka-win64.zip', profile: true, agility: true, shortcut: true,
    requiredChecks: [], actions: [], runtimeDir: null, core: paths.larpExe, shaderDir: null,
    dataDir: paths.dataDir, cacheDir: paths.cacheDir, logs: 'D:/VODKA/logs',
    runnerChoices: [], defaultPins: {}, pickers: [], prefixes: null, importPath: null, keyHints: [], messages: [],
  },
  configPath: 'D:/VODKA/launcher-config.json',
  config: { rememberWindowState: true, language: 'auto', theme: { preset: 'ember', colors: {} }, launch, paths },
  notice: null,
  defaultLaunch: launch,
  singleKeyActions,
  definitions,
}

// Capture actual glyph providers separately from the declared style. A CSS weight
// can be synthesized by Chromium. Inspect postScriptName for the selected face.
const probes = {
  '01-settings': ['.page-title', '.setting-label', '.setting-desc', 'label[for="setting-hdr"]', '.seg-btn'],
  '07-confirm': ['dialog h2', 'dialog .primary'],
  '09-palette': ['.drawer-head-title > span'],
  '13-mods': ['.mod-keys kbd', '.mod-row bdi'],
  '20-capture': ['.kb-capture-prompt'],
  '25-default-key': ['#bind-MoveUp-0'],
}
async function sampleFonts(page, cdp, frame, selectors) {
  const { root } = await cdp.send('DOM.getDocument', { depth: 0 })
  for (const selector of selectors) {
    const { nodeId } = await cdp.send('DOM.querySelector', { nodeId: root.nodeId, selector })
    assert.ok(nodeId, selector)
    const { fonts } = await cdp.send('CSS.getPlatformFontsForNode', { nodeId })
    assert.ok(
      fonts.some((font) => font.glyphCount > 0),
      'No glyphs rendered for ' + selector,
    )
    const css = await page
      .locator(selector)
      .first()
      .evaluate((node) => {
        const { fontFamily, fontWeight, fontSize, fontStyle, lineHeight, letterSpacing } =
          getComputedStyle(node)
        return {
          text: node.innerText,
          fontFamily,
          fontWeight,
          fontSize,
          fontStyle,
          lineHeight,
          letterSpacing,
        }
      })
    const sample = { frame, selector, css, fonts }
    console.log('FONT', JSON.stringify(sample))
    report.samples.push(sample)
  }
}
async function replay(browser, scale) {
  const id = Math.round(scale * 100)
  const viewport = { width: Math.round(1040 / scale), height: Math.round(700 / scale) }
  const ctx = await browser.newContext({
    viewport,
    serviceWorkers: 'block',
    deviceScaleFactor: scale,
    locale: 'zh-CN',
  })
  const page = await ctx.newPage()
  page.setDefaultTimeout(10000)

  const errors = []
  page.on('pageerror', (error) => errors.push(error.message))
  page.on('console', (msg) => {
    if (msg.type() === 'error' || msg.type() === 'warning') errors.push(msg.text())
  })
  const cdp = await ctx.newCDPSession(page)
  await cdp.send('DOM.enable')
  await cdp.send('CSS.enable')
  await page.route('**/*', (route) => {
    const u = new URL(route.request().url())
    if (u.origin !== 'https://offline.invalid') return route.abort()
    const file = path.resolve(dist, u.pathname === '/' ? 'index.html' : '.' + u.pathname)
    return file.startsWith(dist + path.sep) && fs.existsSync(file)
      ? route.fulfill({ path: file })
      : route.abort()
  })
  await page.addInitScript(
    ({ boot, keys }) => {
      let id = 0
      const settings = {}
      const backups = []
      const files = ['ViceHook.dll', 'Kerosene.asi'].map((name) => ({
        name,
        enabled: true,
        conflict: false,
        folder: 'D:/VODKA/mods',
        path: 'D:/VODKA/mods/' + name,
        viaViceHook: name.endsWith('.asi'),
      }))
      window.commands = []
      window.writes = []
      window.settings = settings
      const defaults = {
        keys,
        sensitivity: 0.135,
        enabled: true,
        nativeAim: true,
        aimSensitivity: 0.0015,
        invertY: false,
        menuMouse: true,
        prompts: 'auto',
        keyboardDriving: true,
        vehicleAutoCenter: 'auto',
        nativeActions: true,
        autoPadLayout: true,
        wheelWeaponSwitch: true,
        sprintMode: 'tap',
      }
      let bindings = structuredClone(defaults)
      const bindingFile = 'D:/VODKA/bindings.ini'
      window.__TAURI_INTERNALS__ = {
        metadata: { currentWindow: { label: 'main' }, currentWebview: { label: 'main' } },
        transformCallback: () => ++id,
        invoke: async (cmd, payload) => {
          if (cmd === 'bootstrap') return structuredClone(boot)
          if (cmd === 'check_path' && payload.key === 'gameDir' && !boot.config.paths.gameDir) throw 'Not set'
          if (cmd === 'check_path' || cmd === 'inspect_game_dir') return null
          if (cmd === 'load_bindings' || cmd === 'save_bindings' || cmd === 'reset_bindings') {
            if (cmd !== 'load_bindings') {
              bindings = structuredClone(cmd === 'reset_bindings' ? defaults : payload.bindings)
              window.writes.push({ cmd, bindings })
            }
            return {
              source: {
                path: bindingFile,
                digest: cmd === 'load_bindings' ? null : String(window.writes.length),
              },
              bindings: structuredClone(bindings),
              error: null,
            }
          }
          if (cmd === 'hardware_info')
            return {
              gpu: 'NVIDIA GeForce RTX 4060',
              vendorId: 0x10de,
              vramBytes: 8 * 1024 ** 3,
              logicalCores: 16,
              os: 'Windows 11',
            }
          if (cmd === 'runtime_status' || cmd === 'pc_checks' || cmd === 'find_saves') return []
          window.commands.push(cmd)
          if (cmd === 'current_saves') return {
            dataDir: payload.dataDir, path: payload.dataDir + '/saves', slots: 2, newest: 1780300800, label: null,
          }
          if (cmd === 'list_save_backups') return structuredClone(backups)
          if (cmd === 'backup_saves') {
            const backup = {
              id: 'manual-1', path: payload.dataDir + '/backups/manual-1',
              created: 1780300900, slots: 2, reason: 'Manual backup',
            }
            backups.push(backup)
            window.writes.push({ cmd, dataDir: payload.dataDir })
            return backup
          }
          if (cmd === 'save_settings') {
            window.writes.push({ cmd, changes: payload.changes })
            for (let [k, v] of Object.entries(payload.changes))
              if (v === 'default') delete settings[k]
              else settings[k] = v
            return { ...settings }
          }
          if (cmd === 'save_config') return null
          if (cmd === 'toggle_mod') {
            files.find((x) => x.path === payload.path).enabled = payload.enabled
            return null
          }
          if (cmd === 'load_settings') return { ...settings }
          if (cmd === 'check_update') return { updateAvailable: false, currentVersion: boot.appVersion }
          if (cmd === 'previous_releases') return [{ latestVersion: '1.0.3', assetSize: 100000000 }]
          if (cmd === 'plugin:window|inner_size') return { width: 1040, height: 700 }
          if (cmd === 'plugin:window|scale_factor') return 1
          if (cmd === 'plugin:window|is_maximized') return false
          if (cmd === 'plugin:event|listen') return ++id
          if (cmd.startsWith('plugin:')) return null
          if (cmd === 'list_mods')
            return {
              folders: [{ default: true, path: 'D:/VODKA/mods' }],
              warnings: [],
              noMods: false,
              mods: files,
              vise: null,
            }
          console.warn('Unhandled', cmd)
        },
      }
    },
    { boot, keys },
  )
  await page.goto('https://offline.invalid/')
  await page.waitForSelector('#topbar-launch')
  assert.equal(page.url(), 'https://offline.invalid/')
  assert.equal(await page.title(), 'VODKA')
  assert.equal(await page.locator('vite-error-overlay').count(), 0)

  async function snap(name) {
    const frame = name + '-' + id + '.png'
    await page.evaluate(() => document.fonts.ready)
    await page.screenshot({ path: path.join(out, frame), animations: 'disabled' })
    if (probes[name]) await sampleFonts(page, cdp, frame, probes[name])
    const data = await page.evaluate(() => {
      const get = (e) => e.getBoundingClientRect()
      const issue = []
      for (const el of document.querySelectorAll(
        '.kb-pills,.kb-capture-box,.kb-capture-prompt,.mod-row,.mod-head,.mod-keys,.theme-chip,.setting-row,.setting-label,.setting-desc,.actionbar,.actionbar button,.rail-footer,.rail-update-label,.nav-label,.seg-btn,.underline-tab,.settings-header,.adv-section-title,.app-frame,.canvas-inner,.rail,.version-picker,.version-picker button',
      )) {
        if (!el.clientWidth) continue
        const rect = get(el)
        if (el.scrollWidth - el.clientWidth > 1 || rect.right > innerWidth + 1 || rect.left < -1)
          issue.push([el.className, el.scrollWidth - el.clientWidth, el.innerText.slice(0, 28)])
        if (el.closest('.actionbar') && rect.bottom > innerHeight + 1)
          issue.push(['footer', rect.bottom, innerHeight])
        if (el.classList.contains('setting-row')) {
          const a = el.querySelector('.setting-info'),
            b = el.querySelector('.setting-control-cell')
          if (a && b && get(a).right > get(b).left + 1 && get(a).bottom > get(b).top + 1)
            issue.push(['collision', a.innerText.slice(0, 25)])
        }
      }
      const rail = document.querySelector('.rail'),
        update = document.querySelector('#rail-update-btn')
      return {
        railScroll: rail.scrollHeight - rail.clientHeight,
        railCrop: get(update).bottom - get(rail).bottom,
        issue,
        rows: document.querySelectorAll('.setting-row').length,
        footer: [...document.querySelectorAll('.actionbar button')].map((e) => e.innerText),
        rw: document.documentElement.scrollWidth,
        lang: document.documentElement.lang,
      }
    })

    assert.deepEqual(errors, [], frame)
    assert.deepEqual(data.issue, [], frame)
    assert.equal(data.lang, 'zh-CN')
    assert.ok(data.railCrop <= 1 && data.rw <= viewport.width, frame)
    const focus = await page.evaluate(() => document.activeElement.id || document.activeElement.className)
    console.log(frame, focus)
    report.frames.push({ frame, focus, viewport, scale, ...data })
  }
  async function key(...keys) {
    for (const k of keys) await page.keyboard.press(k)
  }
  async function focused(selector) {
    await page
      .locator(selector + ':focus')
      .first()
      .waitFor({ state: 'visible' })
  }
  // Follow real keyboard focus through settings, a two-stage rollback and the palette.
  await page.locator('#tab-Settings').click()
  await page.mouse.move(3, 3)
  await snap('01-settings')
  await key('ArrowRight')
  await focused('#category-graphics')
  await snap('02-category')
  await key('ArrowRight', 'ArrowDown', 'ArrowDown')
  await focused('#setting-hdr')
  await snap('03-switch')
  const styles = await page.evaluate(() => {
    const get = (selector) => getComputedStyle(document.querySelector(selector))
    return [
      get('.page-title').fontSize,
      get('.setting-label').fontSize,
      get('.setting-label').fontWeight,
      get('.setting-desc').fontSize,
      get('.setting-row:has(:focus-visible)').borderRadius,
      get('.select-native').borderRadius,
      get('.switch-track').width,
      get('.switch-track').height,
    ]
  })
  assert.deepEqual(styles, ['24px', '16px', '600', '14px', '8px', '6px', '42px', '24px'])
  await key('Enter')
  await focused('#setting-hdr:checked')
  await snap('04-toggled')
  await key('Space')
  await focused('#setting-hdr:not(:checked)')
  await key('Escape', 'End', 'ArrowUp', 'ArrowUp', 'ArrowUp')
  await focused('#category-game')
  await snap('05-game')
  await key('Tab')
  await focused('#launcher-language')
  for (let i = 0; i < 20 && !(await page.locator('#previous-versions:focus').count()); i++) await key('Tab')
  await focused('#previous-versions')
  await key('Enter')
  await page.locator('dialog select').waitFor()
  await focused('dialog select')
  await key('v')
  await snap('06-versions')
  await key('Tab', 'ArrowRight')
  await focused('dialog .primary')
  await key('Space')
  await focused('dialog button:not(.primary)')
  await snap('07-confirm')
  await key('Escape')
  await page.locator('dialog').waitFor({ state: 'detached' })
  await focused('#previous-versions')
  await snap('08-cancel')
  assert.equal(await page.evaluate(() => window.commands.includes('install_update')), false)
  await key('Shift+Tab', 'Space')
  await focused('[data-action="close-palette"]')
  await snap('09-palette')
  await key('Escape')
  await focused('#palette-trigger')
  await key('Escape', 'ArrowUp', 'ArrowUp')
  await focused('#category-keybinds')
  await snap('10-controls')
  await page.locator('.kb-pill-key').first().focus()
  await page.keyboard.down('Enter')
  await page.keyboard.down('Enter')
  await page.keyboard.up('Enter')
  await focused('[data-kb-cancel]')
  await key('Escape')
  await focused('.kb-pill-key')
  await key('Escape', 'Home', 'ArrowDown')
  await focused('#category-upscaling')
  await snap('11-upscaling')
  await key('Control+k')
  await focused('#setting-search')
  await page.keyboard.type('gpu')
  await key('Escape')
  await focused('#setting-search')
  assert.equal(await page.locator('#setting-search').inputValue(), '')
  await snap('12-advanced')
  await key('Escape', 'Escape', 'ArrowDown', 'ArrowDown')
  await focused('#tab-Mods')
  await page.locator('[data-mod]').first().waitFor()
  await key('ArrowRight', 'Tab')
  await focused('[data-mod]')
  await snap('13-mods')
  assert.equal(
    await page
      .locator('.mod-keys kbd')
      .first()
      .evaluate((k) => getComputedStyle(k).fontSize),
    '14px',
  )
  await key('ArrowDown', 'Enter')
  await page.locator('[data-mod]:enabled:not(:checked)').first().waitFor()
  await focused('[data-mod]:not(:checked)')
  await snap('14-mod-off')
  await key('Space')
  await page.locator('[data-mod]:enabled:not(:checked)').first().waitFor({ state: 'hidden' })
  await focused('[data-mod]:checked')
  await key('Escape', 'Home')
  await snap('15-play')

  // Restart with clean in-memory settings for reset and key binding checks.
  await page.reload()
  await page.locator('#tab-Settings').click()
  await page.mouse.move(3, 3)
  const calls = (cmd) => page.evaluate((cmd) => window.writes.filter((r) => r.cmd === cmd).length, cmd)
  await key('ArrowRight', 'ArrowRight', 'ArrowDown', 'ArrowDown', 'Enter', 'Escape', 'Shift+Tab')
  await focused('#reset-tab-btn')
  await page.keyboard.down('Enter')
  await page.keyboard.down('Enter')
  await page.keyboard.up('Enter')
  await focused('dialog button:not(.primary)')
  await snap('16-reset')
  assert.equal(await calls('save_settings'), 1)
  await key('Escape')
  await page.locator('dialog').waitFor({ state: 'detached' })
  await focused('#reset-tab-btn')
  assert.equal(await calls('save_settings'), 1)
  assert.equal(await page.evaluate(() => window.settings.hdr), 'on')
  await snap('17-reset-cancel')
  await key('Space', 'ArrowRight')
  await focused('dialog .primary')
  await snap('18-reset-approve')
  await key('Enter')
  await page.locator('dialog').waitFor({ state: 'detached' })
  await page.locator('#reset-tab-btn:disabled').waitFor()
  await focused('#category-graphics')
  await snap('19-reset-done')
  assert.equal(await calls('save_settings'), 2)
  assert.equal(await page.evaluate(() => window.writes.at(-1).changes.hdr), 'default')
  assert.equal(await page.evaluate(() => window.settings.hdr), undefined)
  await key('ArrowDown', 'ArrowDown', 'ArrowDown', 'ArrowDown')
  // Delete on a live binding clears it. On a new slot it must cancel without writing.
  await page.locator('#bind-MoveUp-0').waitFor()
  await page.locator('#bind-MoveUp-0').focus()
  await key('Enter')
  await focused('[data-kb-cancel]')
  await snap('20-capture')
  await key('Delete')
  await focused('#bind-MoveUp-add')
  await snap('21-delete')
  assert.equal(await calls('save_bindings'), 1)
  assert.deepEqual(await page.evaluate(() => window.writes.at(-1).bindings.keys.MoveUp), [])
  await key('Enter', 'Delete')
  await focused('#bind-MoveUp-add')
  assert.equal(await calls('save_bindings'), 1)
  await key('Enter', 'Escape')
  assert.equal(await calls('save_bindings'), 1)
  await key('Enter')
  await page.locator('[data-kb-special="0x2E"]').click()
  await snap('22-bind-delete')
  assert.deepEqual(await page.evaluate(() => window.writes.at(-1).bindings.keys.MoveUp), ['0x2E'])
  await key('Escape', 'Shift+Tab', 'Enter')
  await focused('dialog button:not(.primary)')
  await snap('23-reset-bindings')
  await key('Escape')
  await page.locator('dialog').waitFor({ state: 'detached' })
  await focused('#reset-tab-btn')
  assert.equal(await calls('reset_bindings'), 0)
  await key('Enter', 'ArrowRight', 'Space')
  await page.locator('dialog').waitFor({ state: 'detached' })
  await page.locator('#reset-tab-btn:disabled').waitFor()
  await focused('#category-keybinds')
  await snap('24-bindings-restored')
  assert.equal(await calls('reset_bindings'), 1)
  assert.deepEqual(await page.evaluate(() => window.writes.at(-1).bindings.keys.MoveUp), ['W'])
  await page.locator('#bind-MoveUp-0').focus()
  await snap('25-default-key')
  console.log(
    await page.evaluate(() => window.writes.map((r) => [r.cmd, r.changes?.hdr, r.bindings?.keys.MoveUp])),
  )

  await page.locator('#tab-Saves').click()
  await page.locator('#saves-backup:enabled').click()
  const restore = page.locator('[data-backup-row="manual-1"] [data-action="saves-restore"]')
  await restore.waitFor()
  assert.equal(await calls('backup_saves'), 1)
  assert.equal(await page.evaluate(() => window.writes.at(-1).dataDir), paths.dataDir)
  await restore.scrollIntoViewIfNeeded()
  await snap('26-saves')
  await restore.click()
  await focused('dialog button:not(.primary)')
  await snap('27-restore')
  await key('ArrowRight')
  await focused('dialog .primary')
  await key('Escape')
  await page.locator('dialog').waitFor({ state: 'detached' })
  assert.equal(await page.evaluate(() => window.commands.includes('restore_saves')), false)
  await page.locator('#rail-update-btn').click()
  await page.locator('#menu-check').click()
  await page.locator('#update-result:not([hidden])').waitFor()
  assert.match(await page.locator('#menu-check').getAttribute('title'), /chendaleiQ\/vodka/)
  await snap('28-updates')
  await page.locator('#menu-versions').click()
  await focused('dialog select')
  await key('Escape')
  await page.locator('dialog').waitFor({ state: 'detached' })
  await focused('#rail-update-btn')
  assert.equal(await page.evaluate(() => window.commands.includes('install_update')), false)
  assert.deepEqual(errors, [])
  await ctx.close()
}

async function run() {
  fs.mkdirSync(out, { recursive: true })
  assert.ok(fs.existsSync(path.join(dist, 'index.html')), 'Build launcher/dist before replay')
  assert.equal(keys.MoveUp?.[0], 'W')
  assert.ok(singleKeyActions.length)
  const browser = await chromium.launch({ executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH })
  try {
    report.chromium = browser.version()
    for (const scale of [1, 1.25]) await replay(browser, scale)
    assert.equal(new Set(report.frames.map((f) => f.frame)).size, 56)
    assert.equal(report.samples.length, 2 * Object.values(probes).flat().length)
  } finally {
    await browser.close()
    fs.writeFileSync(path.join(out, 'launcher-fonts.json'), JSON.stringify(report, null, 2) + '\n')
  }
}
run().catch((error) => {
  console.error(error)
  process.exitCode = 1
})
