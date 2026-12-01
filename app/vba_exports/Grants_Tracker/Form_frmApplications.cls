VERSION 1.0 CLASS
BEGIN
  MultiUse = -1  'True
END
Attribute VB_Name = "Form_frmApplications"
Attribute VB_GlobalNameSpace = False
Attribute VB_Creatable = True
Attribute VB_PredeclaredId = True
Attribute VB_Exposed = False
Option Compare Database
Option Explicit

Private Sub Form_Load()
    Me.Caption = "Grant applications - " & WindowsUser()
    Me.cboStatusFilter = "All"
End Sub

Private Sub Form_Current()
    Me.cmdApprove.Enabled = (Me.Status = "Under review")
    Me.lblBalance.Caption = "Remaining: " & Format(RemainingBalance(Nz(Me.txtAwardID, 0)), "Currency")
End Sub

Private Sub cboStatusFilter_AfterUpdate()
    If Me.cboStatusFilter = "All" Then
        Me.FilterOn = False
    Else
        Me.Filter = "Status='" & Me.cboStatusFilter & "'"
        Me.FilterOn = True
    End If
End Sub

Private Sub cmdScore_Click()
    Me.Score = ScoreApplication(Me.ApplicationID)
    Me.Dirty = False
End Sub

Private Sub cmdApprove_Click()
    If Not IsIncomeEligible(Me.ProgramID, Nz(Me.txtHouseholdIncome, 0), Nz(Me.txtHouseholdSize, 1)) Then
        MsgBox "Applicant is not income eligible for this program.", vbExclamation
        Exit Sub
    End If
    Me.Status = "Approved"
    Me.Dirty = False
    LogAudit "Approve application", Me.ApplicationID
    DoCmd.OpenForm "frmAwardEntry", , , "ApplicationID=" & Me.ApplicationID
End Sub

Private Sub cmdReport_Click()
    SendMonthlyProgramReport
    MsgBox "Report sent.", vbInformation
End Sub

Private Sub cmdClose_Click()
    DoCmd.Close acForm, Me.Name
End Sub
