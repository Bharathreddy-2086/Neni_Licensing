VERSION 1.0 CLASS
BEGIN
  MultiUse = -1
END
Attribute VB_Name = "Form_frmEmployees"
Attribute VB_GlobalNameSpace = False
Attribute VB_Creatable = True
Attribute VB_PredeclaredId = True
Attribute VB_Exposed = False
Option Compare Database
Option Explicit

Private Sub Form_Load()
    Me.Caption = "Employee Management"
    Me.cboDept.RowSource = "SELECT DeptID, DeptName FROM Departments ORDER BY DeptName"
End Sub

Private Sub Form_Current()
    Me.lblBand.Caption = "Band: " & modPayroll.GetSalaryBand(Nz(Me.PayGrade, ""))
    Me.lblBonus.Caption = "Est. Bonus: $" & _
        Format(IIf(IsNull(Me.EmployeeID), 0, modPayroll.CalcAnnualBonus(Me.EmployeeID)), "#,##0.00")
End Sub

Private Sub cmdSave_Click()
    If IsNull(Me.FirstName) Or IsNull(Me.LastName) Then
        MsgBox "First and last name are required.", vbExclamation
        Exit Sub
    End If
    If IsNull(Me.Salary) Or Me.Salary <= 0 Then
        MsgBox "Salary must be greater than zero.", vbExclamation
        Exit Sub
    End If
    modPayroll.LogPayrollAction Me.EmployeeID, "UPDATE"
    Me.Dirty = False
End Sub

Private Sub txtSalary_AfterUpdate()
    ' Validate salary against grade band
    Dim band As String
    band = modPayroll.GetSalaryBand(Nz(Me.PayGrade, ""))
    Dim minSalary As Currency
    Dim maxSalary As Currency

    Select Case band
        Case "Entry":     minSalary = 35000: maxSalary = 55000
        Case "Mid":       minSalary = 55000: maxSalary = 80000
        Case "Senior":    minSalary = 80000: maxSalary = 120000
        Case "Executive": minSalary = 120000: maxSalary = 250000
    End Select

    If Me.Salary < minSalary Or Me.Salary > maxSalary Then
        MsgBox "Salary $" & Format(Me.Salary, "#,##0") & " is outside the " & band & _
            " band range ($" & Format(minSalary, "#,##0") & " - $" & Format(maxSalary, "#,##0") & ").", vbExclamation
    End If
End Sub
