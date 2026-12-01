VERSION 1.0 CLASS
BEGIN
  MultiUse = -1
END
Attribute VB_Name = "Report_rptGrantSummary"
Attribute VB_GlobalNameSpace = False
Attribute VB_Creatable = True
Attribute VB_PredeclaredId = True
Attribute VB_Exposed = False
Option Compare Database
Option Explicit

Private Sub Report_Open(Cancel As Integer)
    Me.Caption = "Grant Summary Report - " & Format(Date, "MMMM YYYY")
End Sub

Private Sub Report_NoData(Cancel As Integer)
    MsgBox "No grant data available for this period.", vbInformation
    Cancel = True
End Sub

Private Sub Detail_Format(Cancel As Integer, FormatCount As Integer)
    ' Highlight denied applications
    If Me.Status = "Denied" Then
        Me.txtStatus.ForeColor = RGB(200, 0, 0)
    ElseIf Me.Status = "Approved" Then
        Me.txtStatus.ForeColor = RGB(0, 150, 0)
    End If

    ' Show eligibility tier
    Me.txtTier.Value = IIf(Me.EligibilityScore >= 90, "Tier 1", _
                       IIf(Me.EligibilityScore >= 75, "Tier 2", _
                       IIf(Me.EligibilityScore >= 60, "Tier 3", "Tier 4")))
End Sub

Private Sub ReportFooter_Format(Cancel As Integer, FormatCount As Integer)
    Me.txtGrandTotal.Value = DSum("AwardedAmt", "GrantApplications", "Status='Approved'")
    Me.txtAvgScore.Value   = DAvg("EligibilityScore", "GrantApplications")
    Me.txtApprovalRate.Value = Format( _
        DCount("AppID", "GrantApplications", "Status='Approved'") / _
        IIf(DCount("AppID", "GrantApplications") = 0, 1, DCount("AppID", "GrantApplications")) * 100, _
        "0.0") & "%"
End Sub
