Attribute VB_Name = "modStartup"
Option Compare Database
Option Explicit

' Relinks tables to the back end path stored in tblLocalSettings.
Public Function RelinkBackEnd() As Boolean
    Dim db As DAO.Database, tdf As DAO.TableDef, bePath As String
    Set db = CurrentDb
    bePath = Nz(DLookup("SettingValue", "tblLocalSettings", "SettingName='BackEndPath'"), "")
    If Len(bePath) = 0 Then Exit Function
    For Each tdf In db.TableDefs
        If Len(tdf.Connect) > 0 Then
            tdf.Connect = ";DATABASE=" & bePath
            tdf.RefreshLink
        End If
    Next tdf
    RelinkBackEnd = True
End Function
