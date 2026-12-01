VERSION 1.0 CLASS
BEGIN
  MultiUse = -1  'True
END
Attribute VB_Name = "Form_frmInspection"
Attribute VB_GlobalNameSpace = False
Attribute VB_Creatable = True
Attribute VB_PredeclaredId = True
Attribute VB_Exposed = False
Option Compare Database
Option Explicit

Private Sub Form_Load()
    DoCmd.Maximize
    Me.RecordSource = "Inspections"
    Me.cmdSave.Enabled = False
    Me.lblHint.Caption = ""
End Sub

Private Sub Form_Current()
    Me.lblRecord.Caption = "Record " & Me.CurrentRecord & " of " & Me.Recordset.RecordCount
    Me.cmdSave.Enabled = False
End Sub

Private Sub Form_BeforeUpdate(Cancel As Integer)
    If IsNull(Me.ActiveControl) And Me.ActiveControl.Tag = "required" Then
        MsgBox "Please complete the required field.", vbExclamation
        Cancel = True
    End If
End Sub

Private Sub cmdSave_Click()
    If Me.Dirty Then Me.Dirty = False
    Me.cmdSave.Enabled = False
End Sub

Private Sub cmdNew_Click()
    DoCmd.GoToRecord , , acNewRec
End Sub

Private Sub cmdNext_Click()
    If Not Me.NewRecord Then DoCmd.GoToRecord , , acNext
End Sub

Private Sub cmdPrevious_Click()
    If Me.CurrentRecord > 1 Then DoCmd.GoToRecord , , acPrevious
End Sub

Private Sub cmdPrint_Click()
    DoCmd.OpenReport "rptmInspection", acViewPreview, , "ID=" & Nz(Me.txtID, 0)
End Sub

Private Sub cmdClose_Click()
    DoCmd.Close acForm, Me.Name
End Sub

Private Sub txtInspectionDate_GotFocus()
    Me.txtInspectionDate.BackColor = RGB(255, 255, 204)
    Me.lblHint.Caption = "Enter inspectiondate"
End Sub

Private Sub txtInspectionDate_LostFocus()
    Me.txtInspectionDate.BackColor = RGB(255, 255, 255)
    Me.lblHint.Caption = ""
End Sub

Private Sub txtInspectionDate_AfterUpdate()
    Me.txtInspectionDate = Trim$(Nz(Me.txtInspectionDate, ""))
    Me.cmdSave.Enabled = True
End Sub

Private Sub txtResult_GotFocus()
    Me.txtResult.BackColor = RGB(255, 255, 204)
    Me.lblHint.Caption = "Enter result"
End Sub

Private Sub txtResult_LostFocus()
    Me.txtResult.BackColor = RGB(255, 255, 255)
    Me.lblHint.Caption = ""
End Sub

Private Sub txtResult_AfterUpdate()
    Me.txtResult = Trim$(Nz(Me.txtResult, ""))
    Me.cmdSave.Enabled = True
End Sub

Private Sub txtScore_GotFocus()
    Me.txtScore.BackColor = RGB(255, 255, 204)
    Me.lblHint.Caption = "Enter score"
End Sub

Private Sub txtScore_LostFocus()
    Me.txtScore.BackColor = RGB(255, 255, 255)
    Me.lblHint.Caption = ""
End Sub

Private Sub txtScore_AfterUpdate()
    Me.txtScore = Trim$(Nz(Me.txtScore, ""))
    Me.cmdSave.Enabled = True
End Sub

Private Sub txtNotes_GotFocus()
    Me.txtNotes.BackColor = RGB(255, 255, 204)
    Me.lblHint.Caption = "Enter notes"
End Sub

Private Sub txtNotes_LostFocus()
    Me.txtNotes.BackColor = RGB(255, 255, 255)
    Me.lblHint.Caption = ""
End Sub

Private Sub txtNotes_AfterUpdate()
    Me.txtNotes = Trim$(Nz(Me.txtNotes, ""))
    Me.cmdSave.Enabled = True
End Sub

Private Sub txtFacilityName_GotFocus()
    Me.txtFacilityName.BackColor = RGB(255, 255, 204)
    Me.lblHint.Caption = "Enter facilityname"
End Sub

Private Sub txtFacilityName_LostFocus()
    Me.txtFacilityName.BackColor = RGB(255, 255, 255)
    Me.lblHint.Caption = ""
End Sub

Private Sub txtFacilityName_AfterUpdate()
    Me.txtFacilityName = Trim$(Nz(Me.txtFacilityName, ""))
    Me.cmdSave.Enabled = True
End Sub

Private Sub txtInspectorName_GotFocus()
    Me.txtInspectorName.BackColor = RGB(255, 255, 204)
    Me.lblHint.Caption = "Enter inspectorname"
End Sub

Private Sub txtInspectorName_LostFocus()
    Me.txtInspectorName.BackColor = RGB(255, 255, 255)
    Me.lblHint.Caption = ""
End Sub

Private Sub txtInspectorName_AfterUpdate()
    Me.txtInspectorName = Trim$(Nz(Me.txtInspectorName, ""))
    Me.cmdSave.Enabled = True
End Sub

Private Sub txtFollowUpDate_GotFocus()
    Me.txtFollowUpDate.BackColor = RGB(255, 255, 204)
    Me.lblHint.Caption = "Enter followupdate"
End Sub

Private Sub txtFollowUpDate_LostFocus()
    Me.txtFollowUpDate.BackColor = RGB(255, 255, 255)
    Me.lblHint.Caption = ""
End Sub

Private Sub txtFollowUpDate_AfterUpdate()
    Me.txtFollowUpDate = Trim$(Nz(Me.txtFollowUpDate, ""))
    Me.cmdSave.Enabled = True
End Sub

Private Sub txtRegion_GotFocus()
    Me.txtRegion.BackColor = RGB(255, 255, 204)
    Me.lblHint.Caption = "Enter region"
End Sub

Private Sub txtRegion_LostFocus()
    Me.txtRegion.BackColor = RGB(255, 255, 255)
    Me.lblHint.Caption = ""
End Sub

Private Sub txtRegion_AfterUpdate()
    Me.txtRegion = Trim$(Nz(Me.txtRegion, ""))
    Me.cmdSave.Enabled = True
End Sub

Private Sub txtPermit_GotFocus()
    Me.txtPermit.BackColor = RGB(255, 255, 204)
    Me.lblHint.Caption = "Enter permit"
End Sub

Private Sub txtPermit_LostFocus()
    Me.txtPermit.BackColor = RGB(255, 255, 255)
    Me.lblHint.Caption = ""
End Sub

Private Sub txtPermit_AfterUpdate()
    Me.txtPermit = Trim$(Nz(Me.txtPermit, ""))
    Me.cmdSave.Enabled = True
End Sub

Private Sub txtContact_GotFocus()
    Me.txtContact.BackColor = RGB(255, 255, 204)
    Me.lblHint.Caption = "Enter contact"
End Sub

Private Sub txtContact_LostFocus()
    Me.txtContact.BackColor = RGB(255, 255, 255)
    Me.lblHint.Caption = ""
End Sub

Private Sub txtContact_AfterUpdate()
    Me.txtContact = Trim$(Nz(Me.txtContact, ""))
    Me.cmdSave.Enabled = True
End Sub
