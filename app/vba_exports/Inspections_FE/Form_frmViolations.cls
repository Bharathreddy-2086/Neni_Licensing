VERSION 1.0 CLASS
BEGIN
  MultiUse = -1  'True
END
Attribute VB_Name = "Form_frmViolations"
Attribute VB_GlobalNameSpace = False
Attribute VB_Creatable = True
Attribute VB_PredeclaredId = True
Attribute VB_Exposed = False
Option Compare Database
Option Explicit

Private Sub Form_Load()
    DoCmd.Maximize
    Me.RecordSource = "Violations"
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
    DoCmd.OpenReport "rptmViolations", acViewPreview, , "ID=" & Nz(Me.txtID, 0)
End Sub

Private Sub cmdClose_Click()
    DoCmd.Close acForm, Me.Name
End Sub

Private Sub txtCode_GotFocus()
    Me.txtCode.BackColor = RGB(255, 255, 204)
    Me.lblHint.Caption = "Enter code"
End Sub

Private Sub txtCode_LostFocus()
    Me.txtCode.BackColor = RGB(255, 255, 255)
    Me.lblHint.Caption = ""
End Sub

Private Sub txtCode_AfterUpdate()
    Me.txtCode = Trim$(Nz(Me.txtCode, ""))
    Me.cmdSave.Enabled = True
End Sub

Private Sub txtDescription_GotFocus()
    Me.txtDescription.BackColor = RGB(255, 255, 204)
    Me.lblHint.Caption = "Enter description"
End Sub

Private Sub txtDescription_LostFocus()
    Me.txtDescription.BackColor = RGB(255, 255, 255)
    Me.lblHint.Caption = ""
End Sub

Private Sub txtDescription_AfterUpdate()
    Me.txtDescription = Trim$(Nz(Me.txtDescription, ""))
    Me.cmdSave.Enabled = True
End Sub

Private Sub txtCritical_GotFocus()
    Me.txtCritical.BackColor = RGB(255, 255, 204)
    Me.lblHint.Caption = "Enter critical"
End Sub

Private Sub txtCritical_LostFocus()
    Me.txtCritical.BackColor = RGB(255, 255, 255)
    Me.lblHint.Caption = ""
End Sub

Private Sub txtCritical_AfterUpdate()
    Me.txtCritical = Trim$(Nz(Me.txtCritical, ""))
    Me.cmdSave.Enabled = True
End Sub

Private Sub txtCorrectedOnSite_GotFocus()
    Me.txtCorrectedOnSite.BackColor = RGB(255, 255, 204)
    Me.lblHint.Caption = "Enter correctedonsite"
End Sub

Private Sub txtCorrectedOnSite_LostFocus()
    Me.txtCorrectedOnSite.BackColor = RGB(255, 255, 255)
    Me.lblHint.Caption = ""
End Sub

Private Sub txtCorrectedOnSite_AfterUpdate()
    Me.txtCorrectedOnSite = Trim$(Nz(Me.txtCorrectedOnSite, ""))
    Me.cmdSave.Enabled = True
End Sub

Private Sub txtInspectorNote_GotFocus()
    Me.txtInspectorNote.BackColor = RGB(255, 255, 204)
    Me.lblHint.Caption = "Enter inspectornote"
End Sub

Private Sub txtInspectorNote_LostFocus()
    Me.txtInspectorNote.BackColor = RGB(255, 255, 255)
    Me.lblHint.Caption = ""
End Sub

Private Sub txtInspectorNote_AfterUpdate()
    Me.txtInspectorNote = Trim$(Nz(Me.txtInspectorNote, ""))
    Me.cmdSave.Enabled = True
End Sub

Private Sub txtPhoto_GotFocus()
    Me.txtPhoto.BackColor = RGB(255, 255, 204)
    Me.lblHint.Caption = "Enter photo"
End Sub

Private Sub txtPhoto_LostFocus()
    Me.txtPhoto.BackColor = RGB(255, 255, 255)
    Me.lblHint.Caption = ""
End Sub

Private Sub txtPhoto_AfterUpdate()
    Me.txtPhoto = Trim$(Nz(Me.txtPhoto, ""))
    Me.cmdSave.Enabled = True
End Sub
