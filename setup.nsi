Unicode True
Name "Journal Studio 0.10-dev"
OutFile "dist/Journal-Studio-0.10-dev-Windows-x64.exe"
RequestExecutionLevel user
InstallDir "$LOCALAPPDATA\Programs\Journal Studio"
Page instfiles
UninstPage uninstConfirm
UninstPage instfiles
Section
 SetOutPath "$INSTDIR"
 File "studio.py"
 SetOutPath "$INSTDIR\printing"
 File "printing\*.py"
 SetOutPath "$INSTDIR\assets"
 File /r "assets\*.*"
 SetOutPath "$INSTDIR\runtime"
 File /r "..\win\*.*"
 SetOutPath "$INSTDIR"
 CreateShortcut "$SMPROGRAMS\Journal Studio.lnk" "$INSTDIR\runtime\pythonw.exe" '"$INSTDIR\studio.py"'
 CreateShortcut "$DESKTOP\Journal Studio.lnk" "$INSTDIR\runtime\pythonw.exe" '"$INSTDIR\studio.py"'
 WriteUninstaller "$INSTDIR\Uninstall.exe"
 WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\JournalStudio" "DisplayName" "Journal Studio"
 WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\JournalStudio" "UninstallString" '"$INSTDIR\Uninstall.exe"'
SectionEnd
Section "Uninstall"
 Delete "$SMPROGRAMS\Journal Studio.lnk"
 Delete "$DESKTOP\Journal Studio.lnk"
 Delete "$INSTDIR\studio.py"
 RMDir /r "$INSTDIR\printing"
 Delete "$INSTDIR\Uninstall.exe"
 RMDir /r "$INSTDIR\runtime"
 RMDir /r "$INSTDIR\assets"
 RMDir "$INSTDIR"
 DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\JournalStudio"
SectionEnd
