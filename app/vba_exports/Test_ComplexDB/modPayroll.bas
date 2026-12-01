Attribute VB_Name = "modPayroll"
Option Compare Database
Option Explicit

' Windows API declaration — triggers "Windows API calls" detection
Private Declare PtrSafe Function GetUserNameA Lib "advapi32.dll" _
    (ByVal lpBuffer As String, nSize As Long) As Long

Private Declare PtrSafe Function GetTickCount Lib "kernel32" () As Long

' ── Salary tier logic ─────────────────────────────────────────────────────────

Public Function GetSalaryBand(payGrade As String) As String
    Select Case payGrade
        Case "G1", "G2", "G3"
            GetSalaryBand = "Entry"
        Case "G4", "G5", "G6"
            GetSalaryBand = "Mid"
        Case "G7", "G8", "G9"
            GetSalaryBand = "Senior"
        Case "G10", "G11", "G12"
            GetSalaryBand = "Executive"
        Case Else
            GetSalaryBand = "Unknown"
    End Select
End Function

Public Function CalcAnnualBonus(empID As Long) As Currency
    Dim salary As Currency
    Dim grade As String
    Dim rate As Double
    Dim performanceScore As Double

    salary = DLookup("Salary", "Employees", "EmployeeID = " & empID)
    grade  = DLookup("PayGrade", "Employees", "EmployeeID = " & empID)

    ' Bonus rate by grade band
    If grade >= "G10" Then
        rate = 0.15
    ElseIf grade >= "G7" Then
        rate = 0.10
    ElseIf grade >= "G4" Then
        rate = 0.07
    Else
        rate = 0.05
    End If

    ' Performance multiplier
    performanceScore = DAvg("EligibilityScore", "GrantApplications", "ReviewerID = " & empID)
    If IsNull(performanceScore) Then performanceScore = 70

    If performanceScore >= 90 Then
        rate = rate * 1.2
    ElseIf performanceScore < 50 Then
        rate = rate * 0.8
    End If

    CalcAnnualBonus = salary * rate
End Function

' ── Excel export — triggers "Office automation" detection ─────────────────────

Public Sub ExportPayrollToExcel()
    Dim xl As Object
    Dim wb As Object
    Dim ws As Object
    Dim rs As DAO.Recordset
    Dim row As Integer

    Set xl = CreateObject("Excel.Application")
    xl.Visible = False
    Set wb = xl.Workbooks.Add
    Set ws = wb.Worksheets(1)

    ws.Cells(1, 1) = "EmployeeID"
    ws.Cells(1, 2) = "Name"
    ws.Cells(1, 3) = "Salary"
    ws.Cells(1, 4) = "Bonus"
    ws.Cells(1, 5) = "PayGrade"

    Set rs = CurrentDb().OpenRecordset("SELECT * FROM Employees ORDER BY LastName")
    row = 2
    Do While Not rs.EOF
        ws.Cells(row, 1) = rs!EmployeeID
        ws.Cells(row, 2) = rs!LastName & ", " & rs!FirstName
        ws.Cells(row, 3) = rs!Salary
        ws.Cells(row, 4) = CalcAnnualBonus(rs!EmployeeID)
        ws.Cells(row, 5) = rs!PayGrade
        row = row + 1
        rs.MoveNext
    Loop
    rs.Close

    Dim savePath As String
    savePath = CurrentProject.Path & "\payroll_export.xlsx"
    wb.SaveAs savePath
    wb.Close False
    xl.Quit

    MsgBox "Payroll exported to " & savePath
End Sub

' ── File export — triggers "File import and export" detection ─────────────────

Public Sub ExportPayrollToCSV()
    Dim fileNum As Integer
    Dim rs As DAO.Recordset
    Dim savePath As String

    savePath = CurrentProject.Path & "\payroll_" & Format(Now, "YYYYMMDD") & ".csv"
    fileNum = FreeFile

    Open savePath For Output As #fileNum
    Print #fileNum, "EmployeeID,LastName,FirstName,Salary,PayGrade,Bonus"

    Set rs = CurrentDb().OpenRecordset("SELECT * FROM Employees")
    Do While Not rs.EOF
        Print #fileNum, rs!EmployeeID & "," & rs!LastName & "," & _
            rs!FirstName & "," & rs!Salary & "," & rs!PayGrade & "," & _
            CalcAnnualBonus(rs!EmployeeID)
        rs.MoveNext
    Loop
    rs.Close
    Close #fileNum

    MsgBox "CSV exported: " & savePath
End Sub

' ── Windows API usage ─────────────────────────────────────────────────────────

Public Function GetCurrentWindowsUser() As String
    Dim buf As String
    Dim size As Long
    buf = Space(256)
    size = 256
    GetUserNameA buf, size
    GetCurrentWindowsUser = Left(buf, InStr(buf, Chr(0)) - 1)
End Function

Public Sub LogPayrollAction(empID As Long, action As String)
    Dim userName As String
    userName = GetCurrentWindowsUser()
    CurrentDb().Execute "INSERT INTO AuditLog (EventTime, UserName, Action, TableName, RecordID) " & _
        "VALUES (Now(), '" & userName & "', '" & action & "', 'PayrollAdjustments', " & empID & ")"
End Sub
