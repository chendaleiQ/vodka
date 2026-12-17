import { backendText } from './backend-text'
import { bindDialogKeys } from './confirm'
import { icons } from './controls'
import { setNotice } from './feedback'
import { t } from './i18n'
import { flushPendingWrites } from './pages/settings'
import { el, formatBytes, isBusyProcess, tx } from './render'
import { state } from './state'
import { type UpdateInfo } from './types'
import { esc } from './ui'
import { views } from './views'
import { invoke } from '@tauri-apps/api/core'

const laterKey = 'vodka.updateLater'
let pendingCheck: Promise<void> | undefined
let manualCheckPending = false

function dismissUpdate(): void {
  const version = state.updateInfo?.latestVersion
  if (!version) return
  state.dismissedVersion = version
  try { localStorage.setItem(laterKey, version) } catch { /* session only */ }
  drawUpdateUi()
  el('rail-update-btn')?.focus({ preventScroll: true })
}

function updateBusy(): boolean {
  return state.editingProfile || isBusyProcess() || state.runtimeBusy || state.modsBusy || !!state.setupBusy || state.updateInstalling
}

function releaseSummary(info: UpdateInfo): string {
  const lines = info.notes.split(/\r?\n/).map(line => line.trim())
  const first = lines.find(line => line && !line.startsWith('#') && !line.startsWith('<!--'))
  return (first ?? info.releaseName).replace(/^[-*+]\s+/, '').replace(/\[([^\]]+)\]\([^)]+\)/g, '$1').replace(/[*\x60]/g, '')
}

function updateMenu(): string {
  return `<button type="button" class="rail-update-btn" id="rail-update-btn" popovertarget="update-menu"
      aria-label="${tx('VODKA version')}"></button>
    <div class="action-menu" popover id="update-menu" role="group" aria-label="${tx('VODKA update')}">
      <p>${tx('Installed v{0}', state.boot.appVersion)}</p>
      ${state.boot.platform?.updateMode === 'manual' ? `
      <p>${tx('Download {0} and extract it into a new folder.', state.boot.platform.archive)}</p>
      <button type="button" data-action="open-link" data-link="releases">${icons.download}${tx('Open releases')}</button>` : `
      <button type="button" data-action="review-update" id="menu-update" hidden></button>
      <button type="button" data-action="check-update" id="menu-check" title="${tx('Check for updates (Tencent Cloud)')}">${icons.refresh}${tx('Check for updates')}</button>
      <button type="button" data-action="previous-versions" id="menu-versions" aria-haspopup="dialog">${icons.revert}${tx('Other versions')}</button>
      <p role="status" id="update-result" hidden></p>`}
    </div>`
}

function drawUpdateUi(): void {
  const close = document.querySelector<HTMLButtonElement>('[data-action="win-close"]')
  if (close) close.disabled = updateLocksClose()
  const info = state.updateInfo
  const available = state.boot.platform?.updateMode !== 'manual' && info?.updateAvailable ? info : null
  const version = state.boot.appVersion
  const rail = el<HTMLButtonElement>('rail-update-btn')
  if (rail) {
    rail.disabled = state.updateInstalling
    rail.classList.toggle('has-update', !!available)
    const label = state.updateInstalling ? t('Updating…') : state.updateChecking ? t('Checking…')
      : available ? t('Update v{0}', available.latestVersion) : t('Updates')
    rail.innerHTML = `<bdi dir="ltr" class="rail-update-ver">v${esc(version)}</bdi><span class="rail-update-label">${esc(label)}</span>
      ${available ? `<span class="compact-update">${icons.download}<bdi dir="ltr">v${esc(available.latestVersion)}</bdi></span>` : ''}`
    rail.title = !available && !state.updateInstalling && !state.updateChecking && state.boot.platform?.updateMode !== 'manual'
      ? t('VODKA v{0} — check for updates (Tencent Cloud)', version)
      : `VODKA v${version} · ${label}`
    rail.setAttribute('aria-label', rail.title)
  }
  const review = el<HTMLButtonElement>('menu-update')
  if (review) {
    review.hidden = !available
    review.disabled = updateBusy() || state.updateChecking
    if (available) review.innerHTML = icons.download + tx('Update v{0}', available.latestVersion)
  }
  const check = el<HTMLButtonElement>('menu-check')
  if (check) check.setAttribute('aria-disabled', String(manualCheckPending || state.updateInstalling))
  const versions = el<HTMLButtonElement>('menu-versions')
  if (versions) versions.disabled = updateBusy()
  const progress = el('update-progress')
  if (progress) {
    progress.hidden = !state.updateInstalling
    if (state.updateInstalling) drawInstallProgress(progress)
  }
  const banner = el('update-banner')
  if (!banner) return
  banner.hidden = !available || !state.ready || !!state.process?.active || state.updateInstalling ||
    available.latestVersion === state.dismissedVersion
  if (!available || banner.hidden) return
  if (banner.dataset.version !== available.latestVersion) {
    banner.dataset.version = available.latestVersion
    banner.innerHTML = `
      <div class="update-banner-head">
        ${icons.download}
        <div class="update-banner-copy">
          <strong>${tx('VODKA {0} is available', available.latestVersion)}</strong>
          <small>${esc(releaseSummary(available))}</small>
        </div>
        <div class="update-banner-actions">
          <button type="button" class="btn sm ghost" data-action="dismiss-update">${tx('Later')}</button>
          <button type="button" class="btn sm primary" data-action="review-update">${tx('Update')}</button>
        </div>
      </div>`
  }
  banner.querySelector<HTMLButtonElement>('[data-action="review-update"]')!.disabled = updateBusy() || state.updateChecking
}

function drawInstallProgress(banner: HTMLElement): void {
  const p = state.updateProgress
  const msg = p?.message ? backendText(p.message) : t('Preparing update…')
  const hasTotal = p?.total != null && p.total > 0
  const pct = hasTotal ? Math.min(100, Math.round((p!.bytes / p!.total!) * 100)) : null
  const detail =
    p?.stage === 'downloading' && hasTotal
      ? `${t('{0} / {1}', formatBytes(p.bytes), formatBytes(p.total!))} (${pct}%)`
      : p?.stage === 'downloading' && p.bytes > 0
        ? formatBytes(p.bytes)
        : ''
  banner.innerHTML = `
    <div class="update-banner-head">
      <div class="update-banner-copy">
        <strong>${esc(msg)}</strong>
        ${detail ? `<small>${esc(detail)}</small>` : ''}
      </div>
    </div>
    <div class="update-banner-track${pct == null ? ' indeterminate' : ''}">
      <div class="update-banner-fill" style="width:${pct ?? 35}%"></div>
    </div>`
}

function showCheckResult(text: string, error = false, pending = false): void {
  const result = el('update-result')
  if (!result) return
  result.hidden = false
  result.classList.toggle('error', error)
  result.textContent = text
  if (!pending && !el('update-menu')?.matches(':popover-open')) setNotice(text, error)
}

async function checkForUpdates(manual: boolean): Promise<void> {
  if (state.boot?.platform?.updateMode === 'manual') return
  if (state.updateInstalling || manualCheckPending || (!manual && (state.updateChecking || state.updateInfo))) return
  // A click during the startup check asks for feedback on that same request.
  manualCheckPending = manual
  state.updateChecking = true
  if (manual) showCheckResult(t('Checking…'), false, true)
  drawUpdateUi()
  if (pendingCheck) return pendingCheck
  pendingCheck = runUpdateCheck()
  try {
    await pendingCheck
  } finally {
    pendingCheck = undefined
    manualCheckPending = false
    state.updateChecking = false
    drawUpdateUi()
  }
}

async function runUpdateCheck(): Promise<void> {
  try {
    const info = await invoke<UpdateInfo>('check_update')
    state.updateInfo = info
    if (!state.dismissedVersion) {
      try { state.dismissedVersion = localStorage.getItem(laterKey) ?? '' } catch { /* session only */ }
    }
    if (manualCheckPending) showCheckResult(info.updateAvailable
      ? t('VODKA {0} is available', info.latestVersion)
      : t("You're up to date"))
  } catch (error) {
    if (manualCheckPending) showCheckResult(backendText(String(error)), true)
  }
}

function guardRepeat(event: KeyboardEvent): void {
  if (event.repeat && (event.key === 'Enter' || event.key === ' ')) event.preventDefault()
}

function showUpdate(): void {
  if (state.boot?.platform?.updateMode === 'manual') return
  const info = state.updateInfo
  if (!info?.updateAvailable || state.updateChecking || updateBusy() || document.querySelector('dialog.version-picker')) return
  const dialog = document.createElement('dialog')
  dialog.className = 'version-picker'
  dialog.setAttribute('aria-labelledby', 'version-title')
  const source = t('Tencent Cloud')
  const size = info.assetSize ? ` · ${formatBytes(info.assetSize)}` : ''
  dialog.innerHTML = `
    <h2 id="version-title">${tx('VODKA {0} is available', info.latestVersion)}${esc(size)}</h2>
    <p>${tx('Installed v{0}', info.currentVersion)}</p>
    <p>${tx('VODKA will verify the download against the SHA-256 checksum from {0}.', source)}</p>
    <div class="release-notes" tabindex="0" dir="auto">${esc(info.notes.trim() || info.releaseName)}</div>
    <p>${tx('Your settings, saves and shader cache are kept.')}</p>
    <div class="version-actions">
      <button class="btn" type="button" autofocus>${tx('Cancel')}</button>
      <button class="btn primary" type="button">${tx('Update & Restart')}</button>
    </div>`
  const [cancel, next] = dialog.querySelectorAll('button')
  bindDialogKeys(dialog)
  dialog.onclose = () => dialog.remove()
  cancel.onclick = () => dialog.close()
  next.onclick = event => {
    if (!dialog.open || event.detail > 1 || info.latestVersion !== state.updateInfo?.latestVersion) return
    dialog.close()
    void installUpdate(info)
  }
  document.querySelector('#app')!.append(dialog)
  dialog.showModal()
}

// Lock the editable regions, keeping the progress banner and window buttons
// available. A picker opened before the lock may return even after a failed
// update. Its result belongs to the previous revision and must be discarded.
function setUpdateEditingLocked(locked: boolean): void {
  state.updateInstalling = locked
  if (locked) {
    state.updateRevision++
    state.cacheEdit = undefined
    const cache = el<HTMLInputElement>('path-cacheDir')
    if (cache) cache.value = cache.title = state.config.paths.cacheDir
    state.capturingBind = null
  }
  for (const region of document.querySelectorAll<HTMLElement>('.rail, .page-head, #pane, .actionbar, #palette-drawer')) {
    region.inert = locked || (region.id === 'palette-drawer' && !state.paletteOpen)
  }
}

function updateLocksClose(): boolean {
  return state.updateInstalling && (state.updateProgress?.stage === 'installing' || state.updateProgress?.stage === 'restarting')
}

// Fetch only on request. Keep the selected tag local to this dialog, separate
// from the latest-version banner and any in-flight startup update check.
async function showPreviousVersions(): Promise<void> {
  if (state.boot?.platform?.updateMode === 'manual') return
  if (updateBusy() || document.querySelector('dialog.version-picker')) return
  const dialog = document.createElement('dialog')
  dialog.className = 'version-picker'
  dialog.setAttribute('aria-labelledby', 'version-title')
  dialog.innerHTML = `
    <h2 id="version-title">${tx('Previous versions')}</h2>
    <p role="status">${tx('Loading versions…')}</p>
    <div class="select-wrap" hidden>
      <select class="select-native" aria-label="${tx('Choose a version')}"></select>
      <span class="select-chevron">${icons.chevron}</span>
    </div>
    <div class="version-actions">
      <button class="btn" type="button" autofocus>${tx('Cancel')}</button>
      <button class="btn primary" type="button" hidden disabled>${tx('Roll back')}</button>
    </div>`
  const title = dialog.querySelector('h2')!
  const status = dialog.querySelector('p')!
  const picker = dialog.querySelector('select')!
  const [cancel, next] = dialog.querySelectorAll('button')
  bindDialogKeys(dialog)
  cancel.onclick = () => dialog.close()
  const triggerId = document.activeElement?.id === 'rail-update-btn' ? 'rail-update-btn' : 'previous-versions'
  dialog.onclose = () => {
    dialog.remove()
    if (!state.updateInstalling && document.activeElement === document.body) el(triggerId)?.focus()
  }
  document.querySelector('#app')!.append(dialog)
  dialog.showModal()
  try {
    const versions = await invoke<UpdateInfo[]>('previous_releases')
    if (!dialog.open) return
    if (!versions.length) {
      status.textContent = t('No older versions available.')
      return
    }
    status.textContent = t('Choose a version')
    picker.add(new Option(t('Choose a version'), '', true, true))
    for (const { latestVersion, assetSize } of versions) {
      const size = assetSize ? ' · ' + formatBytes(assetSize) : ''
      const option = new Option('v' + latestVersion + size, latestVersion)
      option.dir = 'ltr'
      picker.add(option)
    }
    picker.parentElement!.hidden = next.hidden = false
    picker.onchange = () => { next.disabled = !picker.value }
    picker.focus()
    next.onclick = () => {
      const version = picker.value
      const selected = versions.find(v => v.latestVersion === version)
      if (!selected) return
      title.textContent = t('Install VODKA v{0}?', version)
      status.textContent = t('This replaces VODKA and its launcher. Your game and saves stay in place. Older versions may ignore newer settings.')
      picker.parentElement!.hidden = true
      next.textContent = t('Install and restart')
      cancel.focus()
      next.onclick = event => {
        // A double-click on Roll back must not approve the replacement.
        if (!dialog.open || event.detail > 1) return
        dialog.close()
        void installUpdate(selected, true)
      }
    }
  } catch (error) {
    const reason = String(error)
    status.textContent = reason.startsWith('Update check failed (Tencent Cloud: ')
      ? backendText(reason)
      : t('Could not load previous versions. Check your connection and try again.')
  }
}

async function installUpdate(info: UpdateInfo, rollback = false): Promise<void> {
  if (state.boot?.platform?.updateMode === 'manual') return
  if (state.updateInstalling) return
  if (state.editingProfile || state.modsBusy || state.setupBusy) {
    setNotice(t('Wait for the current task to finish before updating.'), true)
    return
  }
  if (isBusyProcess()) {
    setNotice(t('Stop VODKA before installing an update.'), true)
    return
  }
  if (state.runtimeBusy) {
    setNotice(t('Wait for runtime installation to finish before updating.'), true)
    return
  }
  const approval = {
    tag: 'v' + info.latestVersion, rollback,
    assetSize: info.assetSize, signedSha256: info.signedSha256,
  }
  setUpdateEditingLocked(true)
  state.updateProgress = { stage: 'checking', message: 'Starting update…', bytes: 0, total: null }
  views.updateChrome()
  try {
    await flushPendingWrites()
    await invoke<UpdateInfo>('install_update', { larpExe: state.config.paths.larpExe, approval })
  } catch (error) {
    setUpdateEditingLocked(false)
    state.updateProgress = undefined
    setNotice(error, true)
    views.updateChrome()
  }
}

export { checkForUpdates, dismissUpdate, drawUpdateUi, guardRepeat, showPreviousVersions, showUpdate, updateLocksClose, updateMenu }
