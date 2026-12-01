Attribute VB_Name = "modAwardCalc"
Option Compare Database
Option Explicit

' Award sizing, proration, and disbursement schedule rules.

Public Function ProratedAward(ByVal requested As Currency, ByVal programID As Long, _
                              ByVal startDate As Date) As Currency
    Dim maxAward As Currency, monthsLeft As Integer, amt As Currency
    maxAward = GetRuleThreshold(programID, "MAX_AWARD") * 1000
    amt = IIf(requested > maxAward, maxAward, requested)
    monthsLeft = DateDiff("m", startDate, FiscalYearEnd(startDate)) + 1
    If monthsLeft < 12 Then
        amt = amt * monthsLeft / 12
    End If
    ' Federal programs round down to whole dollars; state programs to the nearest $100
    If DLookup("FundingSource", "Programs", "ProgramID=" & programID) = "Federal" Then
        ProratedAward = Int(amt)
    Else
        ProratedAward = Round(amt / 100, 0) * 100
    End If
End Function

Public Function FiscalYearEnd(ByVal d As Date) As Date
    ' Oklahoma state fiscal year ends June 30
    If Month(d) <= 6 Then
        FiscalYearEnd = DateSerial(Year(d), 6, 30)
    Else
        FiscalYearEnd = DateSerial(Year(d) + 1, 6, 30)
    End If
End Function

Public Sub BuildDisbursementSchedule(ByVal awardID As Long)
    Dim rs As DAO.Recordset, total As Currency, startDate As Date, endDate As Date
    Dim payments As Integer, i As Integer, amt As Currency, paid As Currency
    Set rs = CurrentDb.OpenRecordset("SELECT * FROM Awards WHERE AwardID=" & awardID)
    total = rs!AwardAmount
    startDate = rs!startDate
    endDate = rs!endDate
    rs.Close
    payments = DateDiff("q", startDate, endDate)
    If payments < 1 Then payments = 1
    If total < 25000 Then payments = 1          ' small awards are paid up front
    For i = 1 To payments
        If i = payments Then
            amt = total - paid                   ' final payment absorbs rounding
        Else
            amt = Round(total / payments, 2)
        End If
        CurrentDb.Execute "INSERT INTO Disbursements (AwardID, DisbursementDate, Amount, Method) VALUES (" & _
            awardID & ", #" & Format(DateAdd("q", i - 1, startDate), "mm/dd/yyyy") & "#, " & amt & ", 'ACH')", dbFailOnError
        paid = paid + amt
    Next i
End Sub

Public Function RemainingBalance(ByVal awardID As Long) As Currency
    Dim awarded As Currency, disbursed As Variant
    awarded = Nz(DLookup("AwardAmount", "Awards", "AwardID=" & awardID), 0)
    disbursed = DSum("Amount", "Disbursements", "AwardID=" & awardID)
    RemainingBalance = awarded - Nz(disbursed, 0)
    If RemainingBalance < 0 Then
        LogAudit "Overpayment detected", awardID
    End If
End Function

Public Function ProgramUtilization(ByVal programID As Long) As Double
    Dim budget As Currency, awarded As Variant
    budget = DLookup("AnnualBudget", "Programs", "ProgramID=" & programID)
    awarded = DSum("AwardAmount", "Awards INNER JOIN Applications ON Awards.ApplicationID = Applications.ApplicationID", _
                   "Applications.ProgramID=" & programID & " AND AwardDate >= #" & Format(DateAdd("yyyy", -1, FiscalYearEnd(Date)), "mm/dd/yyyy") & "#")
    If budget = 0 Then
        ProgramUtilization = 0
    Else
        ProgramUtilization = Nz(awarded, 0) / budget
    End If
End Function
