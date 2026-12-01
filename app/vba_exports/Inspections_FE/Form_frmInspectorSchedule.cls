VERSION 1.0 CLASS
BEGIN
  MultiUse = -1  'True
END
Attribute VB_Name = "Form_frmInspectorSchedule"
Attribute VB_GlobalNameSpace = False
Attribute VB_Creatable = True
Attribute VB_PredeclaredId = True
Attribute VB_Exposed = False
Option Compare Database
Option Explicit

Private Sub Form_Load()
    DoCmd.Maximize
    Me.RecordSource = "Inspectors"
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
    DoCmd.OpenReport "rptmInspectorSchedule", acViewPreview, , "ID=" & Nz(Me.txtID, 0)
End Sub

Private Sub cmdClose_Click()
    DoCmd.Close acForm, Me.Name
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

Private Sub txtWeekOf_GotFocus()
    Me.txtWeekOf.BackColor = RGB(255, 255, 204)
    Me.lblHint.Caption = "Enter weekof"
End Sub

Private Sub txtWeekOf_LostFocus()
    Me.txtWeekOf.BackColor = RGB(255, 255, 255)
    Me.lblHint.Caption = ""
End Sub

Private Sub txtWeekOf_AfterUpdate()
    Me.txtWeekOf = Trim$(Nz(Me.txtWeekOf, ""))
    Me.cmdSave.Enabled = True
End Sub

Private Sub txtPhone_GotFocus()
    Me.txtPhone.BackColor = RGB(255, 255, 204)
    Me.lblHint.Caption = "Enter phone"
End Sub

Private Sub txtPhone_LostFocus()
    Me.txtPhone.BackColor = RGB(255, 255, 255)
    Me.lblHint.Caption = ""
End Sub

Private Sub txtPhone_AfterUpdate()
    Me.txtPhone = Trim$(Nz(Me.txtPhone, ""))
    Me.cmdSave.Enabled = True
End Sub

Private Sub txtSupervisor_GotFocus()
    Me.txtSupervisor.BackColor = RGB(255, 255, 204)
    Me.lblHint.Caption = "Enter supervisor"
End Sub

Private Sub txtSupervisor_LostFocus()
    Me.txtSupervisor.BackColor = RGB(255, 255, 255)
    Me.lblHint.Caption = ""
End Sub

Private Sub txtSupervisor_AfterUpdate()
    Me.txtSupervisor = Trim$(Nz(Me.txtSupervisor, ""))
    Me.cmdSave.Enabled = True
End Sub

Private Sub txtVehicle_GotFocus()
    Me.txtVehicle.BackColor = RGB(255, 255, 204)
    Me.lblHint.Caption = "Enter vehicle"
End Sub

Private Sub txtVehicle_LostFocus()
    Me.txtVehicle.BackColor = RGB(255, 255, 255)
    Me.lblHint.Caption = ""
End Sub

Private Sub txtVehicle_AfterUpdate()
    Me.txtVehicle = Trim$(Nz(Me.txtVehicle, ""))
    Me.cmdSave.Enabled = True
End Sub
