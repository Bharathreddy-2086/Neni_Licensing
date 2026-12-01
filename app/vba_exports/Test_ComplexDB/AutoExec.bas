Attribute VB_Name = "AutoExec"
Option Compare Database
Option Explicit

' AutoExec macro: runs on database open
Sub AutoExec()
    DoCmd.OpenForm "frmMain"
    DoCmd.RunMacro "mcrStartupChecks"
    Call modStartup.InitializeApp
End Sub

Sub AutoClose()
    Call modStartup.CleanupApp
    DoCmd.RunMacro "mcrCleanup"
End Sub
