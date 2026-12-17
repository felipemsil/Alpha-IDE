' Registra (ou remove) o comando "alphaide" na janela Executar (Win+R).
' Grava só na sua conta de usuário (HKCU), sem precisar de administrador.
Option Explicit
Dim fso, sh, pasta, chave, alvo, atual
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh  = CreateObject("WScript.Shell")
pasta = fso.GetParentFolderName(WScript.ScriptFullName)
alvo  = pasta & "\iniciar.vbs"
chave = "HKCU\Software\Microsoft\Windows\CurrentVersion\App Paths\alphaide.exe\"

On Error Resume Next
atual = sh.RegRead(chave)
On Error GoTo 0

If LCase(atual) = LCase(alvo) Then
    If MsgBox("O comando ""alphaide"" já está registrado." & vbCrLf & vbCrLf & _
              "Deseja REMOVER?", vbYesNo + vbQuestion, "Alpha IDE") = vbYes Then
        sh.RegDelete chave
        MsgBox "Removido.", vbInformation, "Alpha IDE"
    End If
Else
    sh.RegWrite chave, alvo, "REG_SZ"
    sh.RegWrite chave & "Path", pasta, "REG_SZ"
    MsgBox "Pronto! Aperte Win+R, digite  alphaide  e Enter." & vbCrLf & vbCrLf & _
           "(Se mover a pasta da IDE, rode este arquivo de novo.)", vbInformation, "Alpha IDE"
End If
