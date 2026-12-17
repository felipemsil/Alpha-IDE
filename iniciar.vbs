' Abre a Alpha IDE sem janela de console.
' Clique duas vezes neste arquivo (ou use Win+R -> alphaide depois de rodar
' registrar_executar.vbs).
Option Explicit
Dim fso, sh, pasta, cmd
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh  = CreateObject("WScript.Shell")
pasta = fso.GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = pasta
cmd = """" & pasta & "\main.py"""

On Error Resume Next
sh.Run "pythonw.exe " & cmd, 0, False
If Err.Number <> 0 Then
    Err.Clear
    ' pythonw fora do PATH: tenta a instalação padrão do Python 3.10
    sh.Run """C:\Program Files\Python310\pythonw.exe"" " & cmd, 0, False
    If Err.Number <> 0 Then
        MsgBox "Não encontrei o pythonw.exe." & vbCrLf & _
               "Abra este arquivo no Bloco de Notas e troque ""pythonw.exe"" " & _
               "pelo caminho completo do seu Python.", vbExclamation, "Alpha IDE"
    End If
End If
