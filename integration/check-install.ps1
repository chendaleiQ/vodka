# Exercise the actual installer in a temporary folder on an isolated CI runner.
$ErrorActionPreference = 'Stop'
$root = Join-Path $env:RUNNER_TEMP 'VODKA setup test'
$setup = (Resolve-Path 'dist/integrated/VODKA-Setup.exe').Path
function Install-Bundle {
    # NSIS requires /D= to be last, without quotes even for spaces.
    $process = Start-Process -FilePath $setup -ArgumentList "/S /D=$root" -PassThru -Wait
    if ($process.ExitCode -ne 0) { throw "Installer failed: $($process.ExitCode)" }
}
function Check-File([string] $name) {
    $path = Join-Path $root $name
    if (!(Test-Path -LiteralPath $path -PathType Leaf)) { throw "Missing $name" }
    return (Get-FileHash -Algorithm SHA256 -LiteralPath $path).Hash
}
if (Test-Path -LiteralPath $root) { throw "Temporary install folder already exists" }
Install-Bundle
$core = Check-File 'vodka.exe'
$launcher = Check-File 'vodka-launcher.exe'
$plugin = Check-File 'mods/Kerosene.asi'
$hostDll = Check-File 'mods/ViceHook.dll'
$zhPath = 'mods/Kerosene/locales/zh-CN.ini'
$chinese = Check-File $zhPath
$messages = [IO.File]::ReadAllText((Join-Path $root $zhPath), [Text.Encoding]::UTF8)
if (!$messages.Contains('text.7F5B26FC7174D12B=趣味面具') -or !$messages.Contains('场景编辑器')) {
    throw 'Chinese menu translations missing from installer'
}
if (!(Select-String -SimpleMatch 'Noto Sans SC' -LiteralPath (Join-Path $root 'licenses/Archivo-OFL.txt'))) {
    throw 'Missing font notice'
}
$null = Check-File 'licenses/THIRD-PARTY.txt'
foreach ($path in @('xinput1_4.dll', 'mods/Kerosene/update.bat', 'mods/Kerosene/updater/install.bat')) {
    if (Test-Path -LiteralPath (Join-Path $root $path)) { throw "Unexpected $path" }
}
$preserve = @('launcher-config.json', 'bindings.ini', 'mods/Kerosene/settings.ini', 'mods/user.asi', 'mods/Kerosene/my-cars.txt')
foreach ($name in $preserve) { [IO.File]::WriteAllText((Join-Path $root $name), "keep-$name") }
foreach ($pair in @(@('Kerosene.asi', '.disabled'), @('ViceHook.dll', '.off'))) {
    $path = Join-Path $root "mods/$($pair[0])"
    Move-Item -LiteralPath $path -Destination ($path + $pair[1])
    [IO.File]::WriteAllText(($path + $pair[1]), 'old plugin')
}
[IO.File]::WriteAllText((Join-Path $root 'vodka.exe'), 'old runtime')
[IO.File]::WriteAllText((Join-Path $root $zhPath), 'old language data')
Install-Bundle
if ((Check-File $zhPath) -ne $chinese -or (Check-File 'vodka.exe') -ne $core -or (Check-File 'vodka-launcher.exe') -ne $launcher -or
    (Check-File 'mods/Kerosene.asi.disabled') -ne $plugin -or (Check-File 'mods/ViceHook.dll.off') -ne $hostDll) {
    throw 'In-place upgrade did not install the right files'
}
if ((Test-Path "$root/mods/Kerosene.asi") -or (Test-Path "$root/mods/ViceHook.dll")) { throw 'Upgrade re-enabled a disabled plugin' }
foreach ($name in $preserve) {
    if ([IO.File]::ReadAllText((Join-Path $root $name)) -ne "keep-$name") { throw "User file changed: $name" }
}
Write-Host 'Fresh setup and in-place upgrade passed, including disabled mods and user files.'
