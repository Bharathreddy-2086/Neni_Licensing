Attribute VB_Name = "modUtility"
Option Compare Database
Option Explicit

#If VBA7 Then
    Private Declare PtrSafe Function GetUserNameA Lib "advapi32.dll" (ByVal lpBuffer As String, nSize As Long) As Long
    Private Declare PtrSafe Function GetComputerNameA Lib "kernel32" (ByVal lpBuffer As String, nSize As Long) As Long
#Else
    Private Declare Function GetUserNameA Lib "advapi32.dll" (ByVal lpBuffer As String, nSize As Long) As Long
    Private Declare Function GetComputerNameA Lib "kernel32" (ByVal lpBuffer As String, nSize As Long) As Long
#End If

Public Function WindowsUser() As String
    Dim buf As String, n As Long
    buf = String$(255, 0)
    n = 255
    If GetUserNameA(buf, n) <> 0 Then WindowsUser = Left$(buf, n - 1)
End Function

Public Sub LogAudit(ByVal action As String, ByVal recordID As Long)
    CurrentDb.Execute "INSERT INTO AuditLog (EventTime, UserName, Action, RecordID) VALUES (Now(), '" & _
        Replace(WindowsUser(), "'", "''") & "', '" & Replace(action, "'", "''") & "', " & recordID & ")"
End Sub
