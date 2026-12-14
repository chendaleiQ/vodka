; VODKA per-user Windows installer (NSIS 3.x / MUI2)
; Built by scripts\build-release.ps1 with:
;   /DVERSION=x.y.z /DPAYLOAD=<staged-vodka-win64-dir> /DICON=<icon.ico> /DOUTFILE=<VODKA-Setup.exe>
;
; Installs into %LOCALAPPDATA%\VODKA (no admin / UAC required) so VODKA's
; built-in self-updater can update vodka-launcher.exe and vodka.exe in place.

Unicode True

!include "MUI2.nsh"

!ifndef VERSION
  !error "VERSION must be defined (/DVERSION=x.y.z)"
!endif
!ifndef PAYLOAD
  !error "PAYLOAD must be defined (/DPAYLOAD=path)"
!endif
!ifndef ICON
  !error "ICON must be defined (/DICON=path)"
!endif
!ifndef OUTFILE
  !error "OUTFILE must be defined (/DOUTFILE=path)"
!endif

!define APP_NAME "VODKA"
!ifdef INTEGRATED
  !define PUBLISHER "chendaleiQ (VODKA + Kerosene)"
!else
  !define PUBLISHER "skuza-oss"
!endif
!define UNINSTALL_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_NAME}"
!define APP_KEY "Software\${APP_NAME}"

Name "${APP_NAME} ${VERSION}"
OutFile "${OUTFILE}"
InstallDir "$LOCALAPPDATA\${APP_NAME}"
InstallDirRegKey HKCU "${APP_KEY}" "InstallDir"
RequestExecutionLevel user
SetCompressor /SOLID lzma
ShowInstDetails show
ShowUnInstDetails show

; Modern UI configuration
!define MUI_ABORTWARNING
!define MUI_ICON "${ICON}"
!define MUI_UNICON "${ICON}"
!define MUI_WELCOMEPAGE_TITLE "$(WelcomeTitle)"
!define MUI_WELCOMEPAGE_TEXT "$(WelcomeText)"
!define MUI_FINISHPAGE_RUN "$INSTDIR\vodka-launcher.exe"
!define MUI_FINISHPAGE_RUN_TEXT "$(RunText)"
!define MUI_FINISHPAGE_NOAUTOCLOSE

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_UNPAGE_FINISH

!insertmacro MUI_LANGUAGE "English"
!insertmacro MUI_LANGUAGE "SimpChinese"

LangString WelcomeTitle ${LANG_ENGLISH} "Install ${APP_NAME} ${VERSION}"
LangString WelcomeTitle ${LANG_SIMPCHINESE} "安装 ${APP_NAME} ${VERSION}"
LangString WelcomeText ${LANG_ENGLISH} "This wizard installs ${APP_NAME} and its launcher into your user folder (no administrator rights needed).$\r$\n$\r$\nAfter installation, launch ${APP_NAME} from your Desktop or Start Menu shortcut to set up your files and start playing."
LangString WelcomeText ${LANG_SIMPCHINESE} "此向导将把 ${APP_NAME} 和启动器安装到你的用户文件夹，无需管理员权限。$\r$\n$\r$\n安装完成后，从桌面或开始菜单打开 ${APP_NAME}，设置游戏文件路径即可开始。"
LangString RunText ${LANG_ENGLISH} "Launch ${APP_NAME}"
LangString RunText ${LANG_SIMPCHINESE} "启动 ${APP_NAME}"
!ifdef INTEGRATED
LangString ModConflict ${LANG_ENGLISH} "Multiple copies of a bundled mod are present. Resolve the conflict in Mods first."
LangString ModConflict ${LANG_SIMPCHINESE} "发现多个相同的内置模组。请先在启动器的「模组」页面解决冲突，再重新安装。"
!endif
LangString UninstallLink ${LANG_ENGLISH} "Uninstall ${APP_NAME}"
LangString UninstallLink ${LANG_SIMPCHINESE} "卸载 ${APP_NAME}"

!ifdef INTEGRATED
; Respect both suffixes recognized by the native Mods page. Do not silently
; enable an existing disabled plugin when the user upgrades with Setup.
!macro CheckMod NAME
  IfFileExists "$INSTDIR\mods\${NAME}.off" 0 +3
    IfFileExists "$INSTDIR\mods\${NAME}.disabled" conflict 0
    IfFileExists "$INSTDIR\mods\${NAME}" conflict 0
  IfFileExists "$INSTDIR\mods\${NAME}.disabled" 0 +2
    IfFileExists "$INSTDIR\mods\${NAME}" conflict 0
!macroend

!macro InstallMod NAME
  StrCpy $0 "${NAME}"
  IfFileExists "$INSTDIR\mods\${NAME}.off" 0 +2
    StrCpy $0 "${NAME}.off"
  IfFileExists "$INSTDIR\mods\${NAME}.disabled" 0 +2
    StrCpy $0 "${NAME}.disabled"
  File /oname=$0 "${PAYLOAD}\mods\${NAME}"
!macroend
!endif

Section "Install" SecInstall
  SetOutPath "$INSTDIR"

  ; Copy only the release payload; never delete user-downloaded runtimes
  ; (dlss, fsr, streamline, D3D12, xess, mfg, mods, bindings.ini) on upgrade.
  !ifdef INTEGRATED
    !insertmacro CheckMod "ViceHook.dll"
    !insertmacro CheckMod "Kerosene.asi"
    Goto install_bundle
    conflict:
      MessageBox MB_OK|MB_ICONSTOP "$(ModConflict)" /SD IDOK
      Abort
    install_bundle:
    File /r /x ViceHook.dll /x Kerosene.asi "${PAYLOAD}\*.*"
    SetOutPath "$INSTDIR\mods"
    !insertmacro InstallMod "ViceHook.dll"
    !insertmacro InstallMod "Kerosene.asi"
    SetOutPath "$INSTDIR"
  !else
    File /r "${PAYLOAD}\*.*"
  !endif

  ; Save install dir for future upgrades
  WriteRegStr HKCU "${APP_KEY}" "InstallDir" "$INSTDIR"

  ; Write uninstaller and HKCU Add/Remove Programs metadata
  WriteUninstaller "$INSTDIR\Uninstall.exe"

  ; Size of the files this installer ships, in KB. Measuring $INSTDIR instead
  ; would walk every runtime, mod and cache the user keeps there, which takes
  ; minutes on an upgrade and delays the shortcuts and registry entries below.
  SectionGetSize ${SecInstall} $0

  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayName" "${APP_NAME}"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "Publisher" "${PUBLISHER}"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayIcon" "$INSTDIR\vodka-launcher.exe,0"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "${UNINSTALL_KEY}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoRepair" 1
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "EstimatedSize" $0

  ; Start Menu and Desktop shortcuts (WorkingDirectory = $INSTDIR)
  CreateDirectory "$SMPROGRAMS\${APP_NAME}"
  CreateShortCut "$SMPROGRAMS\${APP_NAME}\${APP_NAME}.lnk" "$INSTDIR\vodka-launcher.exe" "" "$INSTDIR\vodka-launcher.exe" 0
  Delete "$SMPROGRAMS\${APP_NAME}\Uninstall ${APP_NAME}.lnk"
  Delete "$SMPROGRAMS\${APP_NAME}\卸载 ${APP_NAME}.lnk"
  CreateShortCut "$SMPROGRAMS\${APP_NAME}\$(UninstallLink).lnk" "$INSTDIR\Uninstall.exe"
  CreateShortCut "$DESKTOP\${APP_NAME}.lnk" "$INSTDIR\vodka-launcher.exe" "" "$INSTDIR\vodka-launcher.exe" 0
SectionEnd

Section "Uninstall"
  ; Remove shortcuts
  Delete "$DESKTOP\${APP_NAME}.lnk"
  Delete "$SMPROGRAMS\${APP_NAME}\${APP_NAME}.lnk"
  Delete "$SMPROGRAMS\${APP_NAME}\Uninstall ${APP_NAME}.lnk"
  Delete "$SMPROGRAMS\${APP_NAME}\卸载 ${APP_NAME}.lnk"
  RMDir "$SMPROGRAMS\${APP_NAME}"

  ; Remove only files/folders installed by VODKA (preserve user files if any)
  !include "${UNINSTALL_FILES}"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR\shader-replace"
  RMDir "$INSTDIR\scripts"
  RMDir "$INSTDIR\linux"
  RMDir "$INSTDIR\licenses"
  RMDir "$INSTDIR"

  ; Clean registry entries
  DeleteRegKey HKCU "${UNINSTALL_KEY}"
  DeleteRegKey HKCU "${APP_KEY}"
SectionEnd
