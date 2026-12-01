Attribute VB_Name = "modReports"
Option Compare Database
Option Explicit

' Monthly reporting: exports to Excel, formats the workbook, and emails it to program managers.

Public Sub SendMonthlyProgramReport()
    Dim xl As Object, wb As Object, ws As Object, path As String
    path = Environ("USERPROFILE") & "\Documents\DHS_Grants_" & Format(Date, "yyyymm") & ".xlsx"
    DoCmd.TransferSpreadsheet acExport, acSpreadsheetTypeExcel12Xml, "qryMonthlyAwards", path, True
    Set xl = CreateObject("Excel.Application")
    Set wb = xl.Workbooks.Open(path)
    Set ws = wb.Worksheets(1)
    ws.Rows(1).Font.Bold = True
    ws.Columns("A:H").AutoFit
    ws.Range("E:E").NumberFormat = "$#,##0.00"
    wb.Save
    wb.Close
    xl.Quit
    Set xl = Nothing
    EmailReport path
    LogAudit "Monthly report sent", 0
End Sub

Private Sub EmailReport(ByVal attachmentPath As String)
    Dim ol As Object, msg As Object
    Set ol = CreateObject("Outlook.Application")
    Set msg = ol.CreateItem(0)
    msg.To = "dhs-grant-managers@example.ok.gov"
    msg.Subject = "Grants monthly report " & Format(Date, "mmmm yyyy")
    msg.Body = "Attached is the monthly awards and disbursements report."
    msg.Attachments.Add attachmentPath
    msg.Send
End Sub

Public Sub ExportTreasuryFile()
    ' Fixed-width file picked up nightly by the treasury payment system
    Dim f As Integer, rs As DAO.Recordset
    f = FreeFile
    Open "\\dhs-fs02\treasury\outbound\ach_" & Format(Now, "yyyymmdd") & ".txt" For Output As #f
    Set rs = CurrentDb.OpenRecordset("SELECT * FROM Disbursements WHERE Method='ACH' AND DisbursementDate=Date()")
    Do While Not rs.EOF
        Print #f, Format(rs!DisbursementID, "0000000000") & Format(rs!AwardID, "00000000") & Format(rs!Amount * 100, "000000000000")
        rs.MoveNext
    Loop
    rs.Close
    Close #f
End Sub
