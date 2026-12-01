Attribute VB_Name = "modServiceDue"
Option Compare Database
Option Explicit

' Preventive maintenance rules for the ODOT fleet.

Public Function ServiceIntervalMiles(ByVal makeModel As String, ByVal modelYear As Integer) As Long
    Select Case True
        Case makeModel Like "*dump truck*", makeModel Like "*loader*"
            ServiceIntervalMiles = 4000
        Case modelYear < 2015
            ServiceIntervalMiles = 5000
        Case Else
            ServiceIntervalMiles = 7500
    End Select
End Function

Public Function IsServiceDue(ByVal vehicleID As Long) As Boolean
    Dim odo As Long, lastOdo As Variant, mm As String, yr As Integer, lastDate As Variant
    odo = DLookup("Odometer", "Vehicles", "VehicleID=" & vehicleID)
    mm = DLookup("MakeModel", "Vehicles", "VehicleID=" & vehicleID)
    yr = DLookup("ModelYear", "Vehicles", "VehicleID=" & vehicleID)
    lastOdo = DMax("OdometerAtService", "ServiceRecords", "VehicleID=" & vehicleID & " AND ServiceType='Oil change'")
    lastDate = DMax("ServiceDate", "ServiceRecords", "VehicleID=" & vehicleID & " AND ServiceType='Oil change'")
    If IsNull(lastOdo) Then
        IsServiceDue = True
    ElseIf odo - lastOdo >= ServiceIntervalMiles(mm, yr) Then
        IsServiceDue = True
    ElseIf DateDiff("d", lastDate, Date) > 180 Then
        IsServiceDue = True
    Else
        IsServiceDue = False
    End If
End Function

Public Function CostPerMile(ByVal vehicleID As Long) As Double
    Dim cost As Variant, fuel As Variant, odo As Long
    cost = DSum("Cost", "ServiceRecords", "VehicleID=" & vehicleID)
    fuel = DSum("Cost", "FuelLog", "VehicleID=" & vehicleID)
    odo = DLookup("Odometer", "Vehicles", "VehicleID=" & vehicleID)
    If odo = 0 Then
        CostPerMile = 0
    Else
        CostPerMile = (Nz(cost, 0) + Nz(fuel, 0)) / odo
    End If
End Function

Public Function ReplacementCandidate(ByVal vehicleID As Long) As Boolean
    Dim yr As Integer, odo As Long
    yr = DLookup("ModelYear", "Vehicles", "VehicleID=" & vehicleID)
    odo = DLookup("Odometer", "Vehicles", "VehicleID=" & vehicleID)
    ' Policy: replace at 12 years or 150,000 miles, or when cost per mile exceeds $0.85
    If Year(Date) - yr >= 12 Or odo >= 150000 Then
        ReplacementCandidate = True
    ElseIf CostPerMile(vehicleID) > 0.85 Then
        ReplacementCandidate = True
    Else
        ReplacementCandidate = False
    End If
End Function

Public Sub BuildServiceDueList()
    Dim rs As DAO.Recordset
    CurrentDb.Execute "DELETE FROM tmpServiceDue"
    Set rs = CurrentDb.OpenRecordset("SELECT VehicleID FROM Vehicles")
    Do While Not rs.EOF
        If IsServiceDue(rs!vehicleID) Then
            CurrentDb.Execute "INSERT INTO tmpServiceDue (VehicleID) VALUES (" & rs!vehicleID & ")"
        End If
        rs.MoveNext
    Loop
    rs.Close
    DoCmd.TransferSpreadsheet acExport, acSpreadsheetTypeExcel12Xml, "qryServiceDue", _
        "\\odot-fs01\fleet\ServiceDue_" & Format(Date, "yyyymmdd") & ".xlsx", True
End Sub
