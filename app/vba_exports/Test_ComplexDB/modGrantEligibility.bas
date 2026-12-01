Attribute VB_Name = "modGrantEligibility"
Option Compare Database
Option Explicit

' ── Eligibility scoring ───────────────────────────────────────────────────────

Public Function CalcEligibilityScore(appID As Long) As Double
    Dim rs As DAO.Recordset
    Dim score As Double
    Dim requestedAmt As Currency
    Dim orgAge As Integer

    Set rs = CurrentDb().OpenRecordset( _
        "SELECT * FROM GrantApplications WHERE AppID = " & appID)

    If rs.EOF Then
        CalcEligibilityScore = 0
        Exit Function
    End If

    requestedAmt = rs!RequestedAmt
    score = 0

    ' Tier-based scoring
    If requestedAmt <= 10000 Then
        score = score + 30
    ElseIf requestedAmt <= 25000 Then
        score = score + 20
    ElseIf requestedAmt <= 50000 Then
        score = score + 10
    Else
        score = score + 0
    End If

    ' Eligibility threshold check
    If score >= 50 Then
        score = score * 1.1  ' bonus multiplier for high scorers
    End If

    ' Cap at 100
    If score > 100 Then score = 100

    CalcEligibilityScore = score
    rs.Close
End Function

Public Function IsEligible(appID As Long) As Boolean
    Dim threshold As Double
    threshold = 45.0

    If CalcEligibilityScore(appID) >= threshold Then
        IsEligible = True
    Else
        IsEligible = False
    End If
End Function

' ── Award calculation ─────────────────────────────────────────────────────────

Public Function CalcAwardAmount(appID As Long) As Currency
    Dim score As Double
    Dim requested As Currency
    Dim awarded As Currency
    Dim rate As Double
    Dim cap As Currency

    score = CalcEligibilityScore(appID)
    cap = 50000

    ' Prorate award based on eligibility score band
    Select Case True
        Case score >= 90
            rate = 1.0
        Case score >= 75
            rate = 0.85
        Case score >= 60
            rate = 0.70
        Case score >= 45
            rate = 0.50
        Case Else
            rate = 0
    End Select

    Dim rs As DAO.Recordset
    Set rs = CurrentDb().OpenRecordset( _
        "SELECT RequestedAmt FROM GrantApplications WHERE AppID = " & appID)
    If Not rs.EOF Then requested = rs!RequestedAmt
    rs.Close

    awarded = requested * rate
    If awarded > cap Then awarded = cap

    CalcAwardAmount = awarded
End Function

' ── Batch processing ──────────────────────────────────────────────────────────

Public Sub ProcessAllApplications()
    Dim rs As DAO.Recordset
    Dim awarded As Currency
    Dim appID As Long

    Set rs = CurrentDb().OpenRecordset( _
        "SELECT AppID FROM GrantApplications WHERE Status = 'Pending'")

    Do While Not rs.EOF
        appID = rs!AppID
        If IsEligible(appID) Then
            awarded = CalcAwardAmount(appID)
            CurrentDb().Execute _
                "UPDATE GrantApplications SET AwardedAmt = " & awarded & _
                ", Status = 'Approved', EligibilityScore = " & _
                CalcEligibilityScore(appID) & " WHERE AppID = " & appID
        Else
            CurrentDb().Execute _
                "UPDATE GrantApplications SET Status = 'Denied', AwardedAmt = 0" & _
                " WHERE AppID = " & appID
        End If
        rs.MoveNext
    Loop
    rs.Close
End Sub

' ── Penalty / fee calculation ─────────────────────────────────────────────────

Public Function CalcLatePenalty(appID As Long, daysLate As Integer) As Currency
    Dim basePenalty As Currency
    Dim penaltyRate As Double
    Dim awarded As Currency

    awarded = CalcAwardAmount(appID)
    basePenalty = 250

    If daysLate <= 0 Then
        CalcLatePenalty = 0
        Exit Function
    ElseIf daysLate <= 30 Then
        penaltyRate = 0.02
    ElseIf daysLate <= 60 Then
        penaltyRate = 0.05
    Else
        penaltyRate = 0.10
    End If

    Dim penalty As Currency
    penalty = awarded * penaltyRate
    If penalty < basePenalty Then penalty = basePenalty

    CalcLatePenalty = penalty
End Function

' ── Budget allocation check ───────────────────────────────────────────────────

Public Function HasBudgetCapacity(deptID As Long, amount As Currency) As Boolean
    Dim available As Currency
    available = DSum("AllocAmt", "BudgetAllocations", "DeptID = " & deptID) - _
                DSum("SpentAmt", "BudgetAllocations", "DeptID = " & deptID)

    If available >= amount Then
        HasBudgetCapacity = True
    Else
        HasBudgetCapacity = False
    End If
End Function

Public Function GetBudgetUtilizationRate(deptID As Long) As Double
    Dim alloc As Currency
    Dim spent As Currency
    alloc = DSum("AllocAmt", "BudgetAllocations", "DeptID = " & deptID)
    spent = DSum("SpentAmt", "BudgetAllocations", "DeptID = " & deptID)

    If alloc = 0 Then
        GetBudgetUtilizationRate = 0
    Else
        GetBudgetUtilizationRate = (spent / alloc) * 100
    End If
End Function
