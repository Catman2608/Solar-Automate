; Prevent users from opening the file in the archive
if (InStr(A_ScriptDir, ".zip\") || InStr(A_ScriptDir, ".rar\") || InStr(A_ScriptDir, ".7z\")) {
    MsgBox, 0x40030, Extract Files Required, You must extract the files from the ZIP archive first!`n`nThe macro cannot save settings while running from inside a ZIP file.`n`nPlease:`n1. Right-click the ZIP file`n2. Select "Extract All"`n3. Run the macro from the extracted folder
    ExitApp
}