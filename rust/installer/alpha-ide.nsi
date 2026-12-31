; Instalador da Alpha IDE (versão em Rust) para Windows, feito com NSIS 3.
; Mesmo esquema do PneumaCAD e do EletroSim. Instala só para o usuário atual, sem administrador:
;   %LOCALAPPDATA%\Programs\Alpha IDE
; Projetos e bibliotecas ficam em Documentos\Alpha IDE (o programa vê o desinstalador ao lado).
; Cria atalhos no Menu Iniciar e na Área de Trabalho, associa os arquivos .alf
; e registra o desinstalador em "Aplicativos instalados".
;
; Montagem (veja build.sh):  makensis -DVERSION=0.2.0 -DEXE=caminho\alpha-ide.exe alpha-ide.nsi
; Ícone do .alf: alf-chip (folha com o A e um microcontrolador pequeno)
; Modo silencioso: AlphaIDE-setup-x64.exe /S [/RELAUNCH]
;   /RELAUNCH abre a Alpha IDE no fim (usado pela atualização automática).

Unicode true
ManifestDPIAware true
RequestExecutionLevel user
SetCompressor /SOLID lzma

!ifndef VERSION
  !error "Informe -DVERSION=x.y.z"
!endif
!ifndef EXE
  !define EXE "..\target\x86_64-pc-windows-gnu\release\alpha-ide.exe"
!endif
!ifndef ICONS
  !define ICONS "..\assets"
!endif
!ifndef LIBS
  !define LIBS "..\..\bibliotecas"
!endif
!ifndef ALF_ICON
  !define ALF_ICON "alf-chip"
!endif
!ifndef OUTFILE
  !define OUTFILE "AlphaIDE-setup-x64.exe"
!endif

!define APP "Alpha IDE"
!define EXENAME "AlphaIDE.exe"
!define UNINST_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\AlphaIDE"
!define PROGID "AlphaIDE.Projeto"

Name "${APP} ${VERSION}"
OutFile "${OUTFILE}"
InstallDir "$LOCALAPPDATA\Programs\Alpha IDE"
InstallDirRegKey HKCU "Software\AlphaIDE" "InstallDir"
BrandingText "Alpha IDE ${VERSION}"
VIProductVersion "${VERSION}.0"
VIAddVersionKey /LANG=1046 "ProductName" "Alpha IDE"
VIAddVersionKey /LANG=1046 "FileDescription" "Instalador da Alpha IDE"
VIAddVersionKey /LANG=1046 "FileVersion" "${VERSION}"
VIAddVersionKey /LANG=1046 "ProductVersion" "${VERSION}"
VIAddVersionKey /LANG=1046 "LegalCopyright" "Felipe Messerschmidt"

!include "MUI2.nsh"
!include "FileFunc.nsh"

!define MUI_ICON "${ICONS}\alpha-ide.ico"
!define MUI_UNICON "${ICONS}\alpha-ide.ico"
!define MUI_ABORTWARNING
!define MUI_FINISHPAGE_RUN "$INSTDIR\${EXENAME}"
!define MUI_FINISHPAGE_RUN_TEXT "Abrir a Alpha IDE"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "PortugueseBR"

; Espera a Alpha IDE fechar (a atualização fecha o app logo antes de chamar o instalador).
!macro WaitForUnlock
  StrCpy $R9 0
  wait_loop:
    ClearErrors
    IfFileExists "$INSTDIR\${EXENAME}" 0 wait_done
    Rename "$INSTDIR\${EXENAME}" "$INSTDIR\${EXENAME}.old"
    IfErrors 0 wait_moved
    IntOp $R9 $R9 + 1
    IntCmp $R9 40 wait_ask 0 wait_ask
    Sleep 250
    Goto wait_loop
  wait_ask:
    IfSilent wait_fail
    MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "A Alpha IDE ainda está aberta. Feche-a e clique em Repetir." IDRETRY wait_retry
  wait_fail:
    Abort "A Alpha IDE está aberta e não pôde ser atualizada."
  wait_retry:
    StrCpy $R9 0
    Goto wait_loop
  wait_moved:
    Delete "$INSTDIR\${EXENAME}.old"
  wait_done:
!macroend

Section "Alpha IDE (obrigatório)" SecApp
  SectionIn RO
  SetOutPath "$INSTDIR"
  !insertmacro WaitForUnlock
  File "/oname=${EXENAME}" "${EXE}"
  File "/oname=alpha-ide.ico" "${ICONS}\alpha-ide.ico"
  File "/oname=alf.ico" "${ICONS}\${ALF_ICON}.ico"
  ; Bibliotecas de exemplo (PIC18, Arduino, MicroPython). Na primeira abertura a IDE
  ; copia o que faltar para Documentos\Alpha IDE\bibliotecas.
  SetOutPath "$INSTDIR\bibliotecas"
  File /r "${LIBS}\*.*"
  SetOutPath "$INSTDIR"
  WriteUninstaller "$INSTDIR\Desinstalar.exe"

  CreateDirectory "$SMPROGRAMS\Alpha IDE"
  CreateShortcut "$SMPROGRAMS\Alpha IDE\Alpha IDE.lnk" "$INSTDIR\${EXENAME}" "" "$INSTDIR\alpha-ide.ico"
  CreateShortcut "$SMPROGRAMS\Alpha IDE\Desinstalar a Alpha IDE.lnk" "$INSTDIR\Desinstalar.exe"

  WriteRegStr HKCU "Software\AlphaIDE" "InstallDir" "$INSTDIR"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayName" "Alpha IDE"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNINST_KEY}" "Publisher" "Felipe Messerschmidt"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayIcon" "$INSTDIR\alpha-ide.ico"
  WriteRegStr HKCU "${UNINST_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINST_KEY}" "UninstallString" '"$INSTDIR\Desinstalar.exe"'
  WriteRegStr HKCU "${UNINST_KEY}" "QuietUninstallString" '"$INSTDIR\Desinstalar.exe" /S'
  WriteRegDWORD HKCU "${UNINST_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINST_KEY}" "NoRepair" 1
  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  IntFmt $0 "0x%08X" $0
  WriteRegDWORD HKCU "${UNINST_KEY}" "EstimatedSize" "$0"
SectionEnd

Section "Atalho na Área de Trabalho" SecDesktop
  CreateShortcut "$DESKTOP\Alpha IDE.lnk" "$INSTDIR\${EXENAME}" "" "$INSTDIR\alpha-ide.ico"
SectionEnd

Section "Abrir arquivos .alf com a Alpha IDE" SecAssoc
  WriteRegStr HKCU "Software\Classes\.alf" "" "${PROGID}"
  WriteRegStr HKCU "Software\Classes\${PROGID}" "" "Projeto Alpha IDE"
  WriteRegStr HKCU "Software\Classes\${PROGID}\DefaultIcon" "" "$INSTDIR\alf.ico"
  WriteRegStr HKCU "Software\Classes\${PROGID}\shell\open\command" "" '"$INSTDIR\${EXENAME}" "%1"'
  WriteRegStr HKCU "Software\Classes\Applications\${EXENAME}\shell\open\command" "" '"$INSTDIR\${EXENAME}" "%1"'
  ; "Abrir com" para código-fonte, sem tomar o padrão de outros editores.
  WriteRegStr HKCU "Software\Classes\.c\OpenWithProgids" "${PROGID}.Codigo" ""
  WriteRegStr HKCU "Software\Classes\.ino\OpenWithProgids" "${PROGID}.Codigo" ""
  WriteRegStr HKCU "Software\Classes\.py\OpenWithProgids" "${PROGID}.Codigo" ""
  WriteRegStr HKCU "Software\Classes\${PROGID}.Codigo" "" "Código-fonte"
  WriteRegStr HKCU "Software\Classes\${PROGID}.Codigo\shell\open\command" "" '"$INSTDIR\${EXENAME}" "%1"'
  System::Call 'shell32::SHChangeNotify(i 0x08000000, i 0, p 0, p 0)'
SectionEnd

LangString DESC_App ${LANG_PORTUGUESEBR} "O programa, o desinstalador e o atalho no Menu Iniciar."
LangString DESC_Desktop ${LANG_PORTUGUESEBR} "Um atalho da Alpha IDE na Área de Trabalho."
LangString DESC_Assoc ${LANG_PORTUGUESEBR} "Dois cliques num .alf abrem o projeto. A Alpha IDE também aparece em Abrir com… para .c, .ino e .py."
!insertmacro MUI_FUNCTION_DESCRIPTION_BEGIN
  !insertmacro MUI_DESCRIPTION_TEXT ${SecApp} $(DESC_App)
  !insertmacro MUI_DESCRIPTION_TEXT ${SecDesktop} $(DESC_Desktop)
  !insertmacro MUI_DESCRIPTION_TEXT ${SecAssoc} $(DESC_Assoc)
!insertmacro MUI_FUNCTION_DESCRIPTION_END

Function .onInit
  ; Atualização silenciosa: mantém a pasta já instalada.
  ReadRegStr $0 HKCU "Software\AlphaIDE" "InstallDir"
  StrCmp $0 "" +2 0
  StrCpy $INSTDIR $0
FunctionEnd

Function .onInstSuccess
  ${GetParameters} $0
  ClearErrors
  ${GetOptions} $0 "/RELAUNCH" $1
  IfErrors done
  Exec '"$INSTDIR\${EXENAME}"'
  done:
FunctionEnd

Section "Uninstall"
  Delete "$INSTDIR\${EXENAME}"
  Delete "$INSTDIR\alpha-ide.ico"
  Delete "$INSTDIR\alf.ico"
  Delete "$INSTDIR\Desinstalar.exe"
  RMDir /r "$INSTDIR\bibliotecas"
  RMDir "$INSTDIR"
  Delete "$SMPROGRAMS\Alpha IDE\Alpha IDE.lnk"
  Delete "$SMPROGRAMS\Alpha IDE\Desinstalar a Alpha IDE.lnk"
  RMDir "$SMPROGRAMS\Alpha IDE"
  Delete "$DESKTOP\Alpha IDE.lnk"
  ReadRegStr $0 HKCU "Software\Classes\.alf" ""
  StrCmp $0 "${PROGID}" 0 +2
  DeleteRegKey HKCU "Software\Classes\.alf"
  DeleteRegKey HKCU "Software\Classes\${PROGID}"
  DeleteRegKey HKCU "Software\Classes\${PROGID}.Codigo"
  DeleteRegValue HKCU "Software\Classes\.c\OpenWithProgids" "${PROGID}.Codigo"
  DeleteRegValue HKCU "Software\Classes\.ino\OpenWithProgids" "${PROGID}.Codigo"
  DeleteRegValue HKCU "Software\Classes\.py\OpenWithProgids" "${PROGID}.Codigo"
  DeleteRegKey HKCU "Software\Classes\Applications\${EXENAME}"
  DeleteRegKey HKCU "${UNINST_KEY}"
  DeleteRegKey HKCU "Software\AlphaIDE"
  System::Call 'shell32::SHChangeNotify(i 0x08000000, i 0, p 0, p 0)'
  ; Projetos (Documentos\Alpha IDE), registros e preferências ficam onde estão.
SectionEnd
