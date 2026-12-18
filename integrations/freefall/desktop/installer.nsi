Unicode true
Name "Oxytocin"
OutFile "${BUILD_OUTPUT}\Oxytocin-Setup-x64.exe"
InstallDir "$LOCALAPPDATA\Programs\Oxytocin"
RequestExecutionLevel user
SetCompressor zlib
Icon "${APP_ICON}"
UninstallIcon "${APP_ICON}"
BrandingText "Oxytocin · A fork of Hermes Agent"
VIProductVersion "0.3.0.0"
VIAddVersionKey "ProductName" "Oxytocin"
VIAddVersionKey "FileDescription" "Oxytocin Windows app installer"
VIAddVersionKey "FileVersion" "0.3.0"
VIAddVersionKey "LegalCopyright" "MIT · rnxl and Hermes / Freefall contributors"
Page directory
Page instfiles
UninstPage uninstConfirm
UninstPage instfiles
Section
  SetOutPath "$INSTDIR"
  File /r "${APP_PAYLOAD}\*"
  CreateDirectory "$SMPROGRAMS\Oxytocin"
  CreateShortcut "$SMPROGRAMS\Oxytocin\Oxytocin.lnk" "$INSTDIR\Oxytocin.exe" "" "$INSTDIR\resources\app\ui\icon.ico" 0
  CreateShortcut "$DESKTOP\Oxytocin.lnk" "$INSTDIR\Oxytocin.exe" "" "$INSTDIR\resources\app\ui\icon.ico" 0
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Oxytocin" "DisplayName" "Oxytocin"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Oxytocin" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Oxytocin" "DisplayVersion" "0.3.0"
SectionEnd
Section "Uninstall"
  Delete "$DESKTOP\Oxytocin.lnk"
  Delete "$SMPROGRAMS\Oxytocin\Oxytocin.lnk"
  RMDir "$SMPROGRAMS\Oxytocin"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Oxytocin"
  RMDir /r "$INSTDIR"
SectionEnd
