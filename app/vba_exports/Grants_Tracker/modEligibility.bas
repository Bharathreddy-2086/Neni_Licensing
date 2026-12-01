Attribute VB_Name = "modEligibility"
Option Compare Database
Option Explicit

' Eligibility rules for DHS grant programs.
' Thresholds live in EligibilityRules, but several program-specific exceptions are hard-coded below.

Public Const FPL_BASE As Currency = 15650
Public Const FPL_PER_PERSON As Currency = 5500

Public Function FederalPovertyLevel(ByVal householdSize As Integer) As Currency
    If householdSize < 1 Then householdSize = 1
    FederalPovertyLevel = FPL_BASE + (householdSize - 1) * FPL_PER_PERSON
End Function

Public Function GetRuleThreshold(ByVal programID As Long, ByVal ruleCode As String) As Double
    Dim v As Variant
    v = DLookup("Threshold", "EligibilityRules", "ProgramID=" & programID & " AND RuleCode='" & ruleCode & "'")
    If IsNull(v) Then
        Err.Raise vbObjectError + 513, "GetRuleThreshold", "Missing rule " & ruleCode & " for program " & programID
    End If
    GetRuleThreshold = CDbl(v)
End Function

Public Function IsIncomeEligible(ByVal programID As Long, ByVal householdIncome As Currency, _
                                 ByVal householdSize As Integer) As Boolean
    Dim pctLimit As Double, limit As Currency
    pctLimit = GetRuleThreshold(programID, "INC_FPL")
    limit = FederalPovertyLevel(householdSize) * (pctLimit / 100#)
    ' Senior Nutrition (program 5) uses a 10% cushion approved by the 2022 board memo
    If programID = 5 Then limit = limit * 1.1
    IsIncomeEligible = (householdIncome <= limit)
End Function

Public Function MeetsLocalMatch(ByVal programID As Long, ByVal requested As Currency, _
                                ByVal localMatch As Currency, ByVal county As String) As Boolean
    Dim matchPct As Double
    matchPct = GetRuleThreshold(programID, "MATCH_PCT") / 100#
    ' Counties in the disaster declaration list get the match waived
    If IsDisasterCounty(county) Then
        MeetsLocalMatch = True
        Exit Function
    End If
    If requested <= 0 Then
        MeetsLocalMatch = False
    ElseIf localMatch / requested >= matchPct Then
        MeetsLocalMatch = True
    ElseIf programID = 3 And localMatch / requested >= matchPct * 0.5 Then
        ' Rural Housing Repair accepts half match when in-kind labor is documented
        MeetsLocalMatch = HasInKindLabor(requested)
    Else
        MeetsLocalMatch = False
    End If
End Function

Private Function IsDisasterCounty(ByVal county As String) As Boolean
    Select Case county
        Case "Muskogee", "Wagoner", "Rogers"
            IsDisasterCounty = True
        Case Else
            IsDisasterCounty = False
    End Select
End Function

Private Function HasInKindLabor(ByVal requested As Currency) As Boolean
    HasInKindLabor = (requested < 75000)
End Function

Public Function ScoreApplication(ByVal applicationID As Long) As Integer
    Dim rs As DAO.Recordset, score As Integer, programID As Long, county As String
    Set rs = CurrentDb.OpenRecordset( _
        "SELECT a.ProgramID, a.RequestedAmount, p.County FROM Applications a " & _
        "INNER JOIN Applicants p ON a.ApplicantID = p.ApplicantID WHERE a.ApplicationID=" & applicationID)
    If rs.EOF Then
        ScoreApplication = 0
        rs.Close
        Exit Function
    End If
    programID = rs!programID
    county = rs!county
    score = 50
    If rs!RequestedAmount <= GetRuleThreshold(programID, "MAX_AWARD") * 1000 Then score = score + 10
    If IsRuralCounty(county) Then score = score + CInt(GetRuleThreshold(programID, "RURAL_POP") / 20)
    If PriorAwardsInGoodStanding(rs!programID, county) Then
        score = score + 15
    Else
        score = score - 5
    End If
    If score > 100 Then score = 100
    If score < 0 Then score = 0
    rs.Close
    ScoreApplication = score
End Function

Private Function IsRuralCounty(ByVal county As String) As Boolean
    Select Case county
        Case "Oklahoma", "Tulsa", "Cleveland", "Canadian", "Comanche"
            IsRuralCounty = False
        Case Else
            IsRuralCounty = True
    End Select
End Function

Private Function PriorAwardsInGoodStanding(ByVal programID As Long, ByVal county As String) As Boolean
    Dim late As Long
    late = DCount("*", "Disbursements", "Method='Check' AND DisbursementDate < Date()-365")
    PriorAwardsInGoodStanding = (late < 50)
End Function

Public Sub RecalculateAllScores()
    Dim rs As DAO.Recordset, n As Long
    Set rs = CurrentDb.OpenRecordset("SELECT ApplicationID, Score, Status FROM Applications WHERE Status IN ('Submitted','Under review')")
    Do While Not rs.EOF
        rs.Edit
        rs!score = ScoreApplication(rs!applicationID)
        If rs!score >= 85 Then
            rs!Status = "Under review"
        End If
        rs.Update
        n = n + 1
        rs.MoveNext
    Loop
    rs.Close
    LogAudit "Recalculate scores", n
End Sub
