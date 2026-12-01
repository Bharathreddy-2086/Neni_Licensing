VERSION 1.0 CLASS
BEGIN
  MultiUse = -1
END
Attribute VB_Name = "Form_frmMain"
Attribute VB_GlobalNameSpace = False
Attribute VB_Creatable = True
Attribute VB_PredeclaredId = True
Attribute VB_Exposed = False
Option Compare Database
Option Explicit

Private Sub Form_Load()
    Me.Caption = "OMES Grant Management System"
    RefreshDashboard
End Sub

Private Sub cmdGrants_Click()
    DoCmd.OpenForm "frmGrantApplications"
End Sub

Private Sub cmdEmployees_Click()
    DoCmd.OpenForm "frmEmployees"
End Sub

Private Sub cmdReports_Click()
    DoCmd.OpenReport "rptGrantSummary", acViewPreview
    DoCmd.OpenReport "rptPayrollSummary", acViewPreview
End Sub

Private Sub cmdExportPayroll_Click()
    modPayroll.ExportPayrollToExcel
End Sub

Private Sub cmdProcessGrants_Click()
    If MsgBox("Process all pending grant applications?", vbYesNo) = vbYes Then
        modGrantEligibility.ProcessAllApplications
        RefreshDashboard
    End If
End Sub

Private Sub RefreshDashboard()
    Me.lblTotalApps.Caption = "Total Applications: " & DCount("AppID", "GrantApplications")
    Me.lblPending.Caption   = "Pending: " & DCount("AppID", "GrantApplications", "Status='Pending'")
    Me.lblApproved.Caption  = "Approved: " & DCount("AppID", "GrantApplications", "Status='Approved'")
    Me.lblTotalAwarded.Caption = "Total Awarded: $" & _
        Format(DSum("AwardedAmt", "GrantApplications", "Status='Approved'"), "#,##0.00")
    Me.lblBudgetUtil.Caption = "Finance Budget Utilization: " & _
        Format(modGrantEligibility.GetBudgetUtilizationRate(1), "0.0") & "%"
End Sub
