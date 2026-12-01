VERSION 1.0 CLASS
BEGIN
  MultiUse = -1  'True
END
Attribute VB_Name = "Form_frmMain"
Attribute VB_GlobalNameSpace = False
Attribute VB_Creatable = True
Attribute VB_PredeclaredId = True
Attribute VB_Exposed = False
Option Compare Database
Option Explicit

Private Sub Form_Load()
    DoCmd.ShowToolbar "Ribbon", acToolbarNo
    Me.lblVersion.Caption = "Inspections v3.2 - " & DLookup("SettingValue", "tblLocalSettings", "SettingName='DefaultRegion'")
End Sub

Private Sub cmdInspections_Click()
    DoCmd.OpenForm "frmInspection"
End Sub

Private Sub cmdFacilities_Click()
    DoCmd.OpenForm "frmFacility"
End Sub

Private Sub cmdViolations_Click()
    DoCmd.OpenForm "frmViolations"
End Sub

Private Sub cmdSchedule_Click()
    DoCmd.OpenForm "frmInspectorSchedule"
End Sub

Private Sub cmdReports_Click()
    DoCmd.OpenReport "rptMonthlySummary", acViewPreview
End Sub

Private Sub cmdExit_Click()
    If MsgBox("Close the Inspections application?", vbYesNo + vbQuestion) = vbYes Then DoCmd.Quit
End Sub
