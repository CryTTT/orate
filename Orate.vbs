Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
dir = fso.GetParentFolderName(WScript.ScriptFullName)
pythonw = dir & "\.venv\Scripts\pythonw.exe"
script = dir & "\main.py"
extraArgs = ""
For Each a In WScript.Arguments
    extraArgs = extraArgs & " " & a
Next
shell.CurrentDirectory = dir
shell.Run """" & pythonw & """ """ & script & """" & extraArgs, 0, False
