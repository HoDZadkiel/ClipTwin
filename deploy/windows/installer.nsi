; ClipTwin 安裝程式。由 src/scripts/build_windows.py 呼叫 makensis，不要單獨編譯。
; 只裝給目前的使用者，不需要系統管理員。資料庫在 %LOCALAPPDATA%\ClipTwin，升級不會動到。
Unicode true
!include MUI2.nsh
!include LogicLib.nsh
!include x64.nsh

!define UNINST "Software\Microsoft\Windows\CurrentVersion\Uninstall\ClipTwin"
Name "ClipTwin"
OutFile "${OUTPUT}"
InstallDir "$LOCALAPPDATA\Programs\ClipTwin"
InstallDirRegKey HKCU "${UNINST}" "InstallLocation"
RequestExecutionLevel user
SetCompressor /SOLID lzma
SetCompressorDictSize 64  ; 兩個執行檔內容幾乎相同，字典夠大才壓得掉
ManifestDPIAware true
BrandingText "ClipTwin ${VERSION}"
VIProductVersion "${NUMERIC}"
VIAddVersionKey /LANG=1028 "ProductName" "ClipTwin"
VIAddVersionKey /LANG=1028 "CompanyName" "HoDZadkiel"
VIAddVersionKey /LANG=1028 "FileDescription" "ClipTwin 安裝程式"
VIAddVersionKey /LANG=1028 "FileVersion" "${VERSION}"
VIAddVersionKey /LANG=1028 "ProductVersion" "${VERSION}"
VIAddVersionKey /LANG=1028 "LegalCopyright" "HoDZadkiel"

!define MUI_ICON "..\..\src\cliptwin\ui\cliptwin.ico"
!define MUI_UNICON "..\..\src\cliptwin\ui\cliptwin.ico"
!define MUI_ABORTWARNING
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\ClipTwinApp.exe"
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_COMPONENTS
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "TradChinese"

; 執行中的程式檔案不能覆蓋：請使用者關閉後再繼續
!macro WaitClosed dir
  ${Do}
    StrCpy $1 ""  ; 有檔案被鎖住時設為 1。${Errors} 讀過一次就會清除，不能留到後面再判斷
    ${If} ${FileExists} "${dir}\ClipTwinApp.exe"
      ClearErrors
      FileOpen $0 "${dir}\ClipTwinApp.exe" a
      ${If} ${Errors}
        StrCpy $1 1
      ${Else}
        FileClose $0
      ${EndIf}
    ${EndIf}
    ${If} ${FileExists} "${dir}\cliptwin.exe"
      ClearErrors
      FileOpen $0 "${dir}\cliptwin.exe" a
      ${If} ${Errors}
        StrCpy $1 1
      ${Else}
        FileClose $0
      ${EndIf}
    ${EndIf}
    ${If} $1 == ""
      ${ExitDo}
    ${EndIf}
    MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "ClipTwin 還在執行。請關閉 ClipTwin 視窗、終端機裡的 cliptwin，以及正在使用它的 AI 程式（例如 Claude Code），再按「重試」。" /SD IDCANCEL IDRETRY +2
    Abort "已取消"
  ${Loop}
!macroend

Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_ICONSTOP "ClipTwin 需要 64 位元的 Windows 10 或 11。" /SD IDOK
    Abort
  ${EndIf}
FunctionEnd

Section "ClipTwin（必要）" SecApp
  SectionIn RO
  !insertmacro WaitClosed "$INSTDIR"
  ; 只有確定是 ClipTwin 的資料夾才清掉舊版的程式庫，不碰使用者自己選的資料夾裡的其他東西
  ${If} ${FileExists} "$INSTDIR\ClipTwinApp.exe"
    RMDir /r "$INSTDIR\_internal"
  ${ElseIf} ${FileExists} "$INSTDIR\_internal\*.*"
    MessageBox MB_ICONSTOP "這個資料夾已有其他程式的 _internal 資料夾，請換一個安裝位置。" /SD IDOK
    Abort "請換一個安裝位置"
  ${EndIf}
  SetOutPath "$INSTDIR"
  File /r "${SOURCE}\*"
  WriteUninstaller "$INSTDIR\uninstall.exe"
  CreateShortcut "$SMPROGRAMS\ClipTwin.lnk" "$INSTDIR\ClipTwinApp.exe"
  WriteRegStr HKCU "${UNINST}" "DisplayName" "ClipTwin"
  WriteRegStr HKCU "${UNINST}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNINST}" "Publisher" "HoDZadkiel"
  WriteRegStr HKCU "${UNINST}" "DisplayIcon" "$INSTDIR\ClipTwinApp.exe"
  WriteRegStr HKCU "${UNINST}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINST}" "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegStr HKCU "${UNINST}" "QuietUninstallString" '"$INSTDIR\uninstall.exe" /S'
  WriteRegDWORD HKCU "${UNINST}" "EstimatedSize" ${SIZE_KB}
  WriteRegDWORD HKCU "${UNINST}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINST}" "NoRepair" 1
SectionEnd

Section "桌面捷徑" SecDesktop
  CreateShortcut "$DESKTOP\ClipTwin.lnk" "$INSTDIR\ClipTwinApp.exe"
SectionEnd

; PATH 由 cliptwin.exe 自己改：NSIS 的字串最長 1024 字，會截斷較長的 PATH
Section "在終端機使用 cliptwin 指令（加入 PATH）" SecPath
  nsExec::Exec '"$INSTDIR\cliptwin.exe" path add'
  Pop $0
  ${If} $0 != 0
    DetailPrint "沒有加入 PATH，要用完整路徑執行 cliptwin.exe"
  ${EndIf}
SectionEnd

Section "un.ClipTwin 程式" UnApp
  SectionIn RO
  !insertmacro WaitClosed "$INSTDIR"
  nsExec::Exec '"$INSTDIR\cliptwin.exe" path remove'
  Pop $0
  Delete "$INSTDIR\ClipTwinApp.exe"
  Delete "$INSTDIR\cliptwin.exe"
  Delete "$INSTDIR\THIRD-PARTY-LICENSES.txt"
  RMDir /r "$INSTDIR\_internal"
  Delete "$INSTDIR\uninstall.exe"
  RMDir "$INSTDIR"  ; 裡面還有別的檔案時不會刪
  Delete "$SMPROGRAMS\ClipTwin.lnk"
  Delete "$DESKTOP\ClipTwin.lnk"
  DeleteRegKey HKCU "${UNINST}"
SectionEnd

Section /o "un.掃描結果與判斷紀錄（你的圖片不會動到）" UnData
  Delete "$LOCALAPPDATA\ClipTwin\cliptwin.db"
  Delete "$LOCALAPPDATA\ClipTwin\cliptwin.db-wal"
  Delete "$LOCALAPPDATA\ClipTwin\cliptwin.db-shm"
  Delete "$LOCALAPPDATA\ClipTwin\app.log"
  RMDir "$LOCALAPPDATA\ClipTwin"
SectionEnd
