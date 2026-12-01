Attribute VB_Name = "modStartup"
Option Compare Database
Option Explicit

Public Sub InitializeApp()
    ' Run startup macro sequence
    DoCmd.RunMacro "mcrStartupChecks"
    DoCmd.RunMacro "mcrLoadLookups"
    DoCmd.RunMacro "mcrSetPermissions"

    ' Deprecated DAO usage — triggers deprecated API detection
    Dim ws As DAO.Workspace
    Set ws = DBEngine.Workspaces(0)

    Dim db As DAO.Database
    Set db = ws.OpenDatabase(CurrentProject.FullName, False, True)

    Dim rs As DAO.Recordset
    Set rs = db.OpenRecordset("SELECT COUNT(*) FROM Employees")
    rs.MoveFirst
    rs.MoveLast

    If rs.RecordCount > 0 Then
        DoCmd.OpenForm "frmMain"
    End If

    rs.Close
    db.Close
End Sub

Public Sub CleanupApp()
    DoCmd.RunMacro "mcrCleanup"
    DoCmd.Close acForm, "frmMain", acSaveNo
End Sub

Public Function CheckDatabaseVersion() As Boolean
    Dim ver As String
    ver = DLookup("SettingValue", "AppSettings", "SettingName = 'Version'")

    If IsNull(ver) Then
        CheckDatabaseVersion = False
        Exit Function
    End If

    Dim parts() As String
    parts = Split(ver, ".")
    Dim major As Integer
    major = CInt(parts(0))

    If major >= 2 Then
        CheckDatabaseVersion = True
    Else
        MsgBox "Database version " & ver & " is outdated. Please upgrade.", vbCritical
        CheckDatabaseVersion = False
    End If
End Function

Public Sub RunDailyMaintenance()
    ' Shell command — triggers "Shell / process execution" detection
    Shell "cmd.exe /c compact /c /s:" & CurrentProject.Path, vbHide

    DoCmd.RunMacro "mcrDailyMaintenance"

    ' Compact and repair via shell
    Dim dbPath As String
    dbPath = CurrentProject.FullName
    Shell "cmd.exe /c ""C:\Program Files\Microsoft Office\root\Office16\MSACCESS.EXE"" " & _
        Chr(34) & dbPath & Chr(34) & " /compact", vbHide
End Sub
