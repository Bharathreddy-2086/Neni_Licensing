VERSION 1.0 CLASS
BEGIN
  MultiUse = -1
END
Attribute VB_Name = "Form_frmGrantApplications"
Attribute VB_GlobalNameSpace = False
Attribute VB_Creatable = True
Attribute VB_PredeclaredId = True
Attribute VB_Exposed = False
Option Compare Database
Option Explicit

' ── Form events (UI lines) ────────────────────────────────────────────────────

Private Sub Form_Load()
    Me.Caption = "Grant Applications - " & Format(Date, "YYYY")
    Me.cboStatus.RowSource = "SELECT DISTINCT Status FROM GrantApplications ORDER BY Status"
    DoCmd.RunMacro "mcrLoadGrantLookups"
End Sub

Private Sub Form_Current()
    UpdateScoreDisplay
    Me.cmdApprove.Enabled = (Me.Status = "Pending")
    Me.cmdDeny.Enabled = (Me.Status = "Pending")
End Sub

Private Sub cmdApprove_Click()
    If Not modGrantEligibility.IsEligible(Me.AppID) Then
        MsgBox "Application does not meet eligibility threshold.", vbExclamation
        Exit Sub
    End If
    Dim awarded As Currency
    awarded = modGrantEligibility.CalcAwardAmount(Me.AppID)
    Me.AwardedAmt = awarded
    Me.Status = "Approved"
    Me.Dirty = False
    MsgBox "Approved. Award: $" & Format(awarded, "#,##0.00"), vbInformation
End Sub

Private Sub cmdDeny_Click()
    Me.Status = "Denied"
    Me.AwardedAmt = 0
    Me.Dirty = False
End Sub

Private Sub txtRequestedAmt_AfterUpdate()
    UpdateScoreDisplay
End Sub

' ── Business logic in form ────────────────────────────────────────────────────

Private Sub UpdateScoreDisplay()
    If IsNull(Me.AppID) Or Me.NewRecord Then Exit Sub

    Dim score As Double
    score = modGrantEligibility.CalcEligibilityScore(Me.AppID)
    Me.lblScore.Caption = "Score: " & Format(score, "0.0")

    ' IIF in form code — query BRL hit
    Me.lblEligible.Caption = IIf(score >= 45, "ELIGIBLE", "NOT ELIGIBLE")

    ' DLookup — query BRL hit
    Dim deptBudget As Currency
    deptBudget = DLookup("AllocAmt", "BudgetAllocations", _
        "DeptID = " & DLookup("DeptID", "Departments", "DeptName = 'Finance'"))

    ' DSum — query BRL hit
    Dim totalAwarded As Currency
    totalAwarded = DSum("AwardedAmt", "GrantApplications", "Status = 'Approved'")

    Me.lblBudgetRemaining.Caption = "Budget remaining: $" & _
        Format(deptBudget - totalAwarded, "#,##0.00")
End Sub

Private Sub ValidateApplication()
    Dim errors As String
    errors = ""

    If IsNull(Me.ApplicantName) Or Me.ApplicantName = "" Then
        errors = errors & "- Applicant name is required." & vbCrLf
    End If

    If IsNull(Me.RequestedAmt) Or Me.RequestedAmt <= 0 Then
        errors = errors & "- Requested amount must be greater than zero." & vbCrLf
    End If

    If Me.RequestedAmt > 100000 Then
        errors = errors & "- Requested amount exceeds maximum grant limit of $100,000." & vbCrLf
    End If

    ' Complex WHERE equivalent — DCount with condition
    Dim existingApps As Long
    existingApps = DCount("AppID", "GrantApplications", _
        "ApplicantName = '" & Me.ApplicantName & "' AND Status = 'Approved' AND AppID <> " & _
        IIf(IsNull(Me.AppID), 0, Me.AppID))

    If existingApps > 0 Then
        errors = errors & "- Applicant already has an approved grant this cycle." & vbCrLf
    End If

    If errors <> "" Then
        MsgBox "Please correct the following:" & vbCrLf & errors, vbExclamation
    End If
End Sub

Private Sub Form_BeforeUpdate(Cancel As Integer)
    ValidateApplication
End Sub
