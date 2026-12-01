VERSION 1.0 CLASS
BEGIN
  MultiUse = -1  'True
END
Attribute VB_Name = "Form_frmFacility"
Attribute VB_GlobalNameSpace = False
Attribute VB_Creatable = True
Attribute VB_PredeclaredId = True
Attribute VB_Exposed = False
Option Compare Database
Option Explicit

Private Sub Form_Load()
    DoCmd.Maximize
    Me.RecordSource = "Facilities"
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
    DoCmd.OpenReport "rptmFacility", acViewPreview, , "ID=" & Nz(Me.txtID, 0)
End Sub

Private Sub cmdClose_Click()
    DoCmd.Close acForm, Me.Name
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

Private Sub txtFacilityType_GotFocus()
    Me.txtFacilityType.BackColor = RGB(255, 255, 204)
    Me.lblHint.Caption = "Enter facilitytype"
End Sub

Private Sub txtFacilityType_LostFocus()
    Me.txtFacilityType.BackColor = RGB(255, 255, 255)
    Me.lblHint.Caption = ""
End Sub

Private Sub txtFacilityType_AfterUpdate()
    Me.txtFacilityType = Trim$(Nz(Me.txtFacilityType, ""))
    Me.cmdSave.Enabled = True
End Sub

Private Sub txtAddress_GotFocus()
    Me.txtAddress.BackColor = RGB(255, 255, 204)
    Me.lblHint.Caption = "Enter address"
End Sub

Private Sub txtAddress_LostFocus()
    Me.txtAddress.BackColor = RGB(255, 255, 255)
    Me.lblHint.Caption = ""
End Sub

Private Sub txtAddress_AfterUpdate()
    Me.txtAddress = Trim$(Nz(Me.txtAddress, ""))
    Me.cmdSave.Enabled = True
End Sub

Private Sub txtCity_GotFocus()
    Me.txtCity.BackColor = RGB(255, 255, 204)
    Me.lblHint.Caption = "Enter city"
End Sub

Private Sub txtCity_LostFocus()
    Me.txtCity.BackColor = RGB(255, 255, 255)
    Me.lblHint.Caption = ""
End Sub

Private Sub txtCity_AfterUpdate()
    Me.txtCity = Trim$(Nz(Me.txtCity, ""))
    Me.cmdSave.Enabled = True
End Sub

Private Sub txtCounty_GotFocus()
    Me.txtCounty.BackColor = RGB(255, 255, 204)
    Me.lblHint.Caption = "Enter county"
End Sub

Private Sub txtCounty_LostFocus()
    Me.txtCounty.BackColor = RGB(255, 255, 255)
    Me.lblHint.Caption = ""
End Sub

Private Sub txtCounty_AfterUpdate()
    Me.txtCounty = Trim$(Nz(Me.txtCounty, ""))
    Me.cmdSave.Enabled = True
End Sub

Private Sub txtOwner_GotFocus()
    Me.txtOwner.BackColor = RGB(255, 255, 204)
    Me.lblHint.Caption = "Enter owner"
End Sub

Private Sub txtOwner_LostFocus()
    Me.txtOwner.BackColor = RGB(255, 255, 255)
    Me.lblHint.Caption = ""
End Sub

Private Sub txtOwner_AfterUpdate()
    Me.txtOwner = Trim$(Nz(Me.txtOwner, ""))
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

Private Sub txtEmail_GotFocus()
    Me.txtEmail.BackColor = RGB(255, 255, 204)
    Me.lblHint.Caption = "Enter email"
End Sub

Private Sub txtEmail_LostFocus()
    Me.txtEmail.BackColor = RGB(255, 255, 255)
    Me.lblHint.Caption = ""
End Sub

Private Sub txtEmail_AfterUpdate()
    Me.txtEmail = Trim$(Nz(Me.txtEmail, ""))
    Me.cmdSave.Enabled = True
End Sub

Private Sub txtPermitNumber_GotFocus()
    Me.txtPermitNumber.BackColor = RGB(255, 255, 204)
    Me.lblHint.Caption = "Enter permitnumber"
End Sub

Private Sub txtPermitNumber_LostFocus()
    Me.txtPermitNumber.BackColor = RGB(255, 255, 255)
    Me.lblHint.Caption = ""
End Sub

Private Sub txtPermitNumber_AfterUpdate()
    Me.txtPermitNumber = Trim$(Nz(Me.txtPermitNumber, ""))
    Me.cmdSave.Enabled = True
End Sub

Private Sub txtPermitExpires_GotFocus()
    Me.txtPermitExpires.BackColor = RGB(255, 255, 204)
    Me.lblHint.Caption = "Enter permitexpires"
End Sub

Private Sub txtPermitExpires_LostFocus()
    Me.txtPermitExpires.BackColor = RGB(255, 255, 255)
    Me.lblHint.Caption = ""
End Sub

Private Sub txtPermitExpires_AfterUpdate()
    Me.txtPermitExpires = Trim$(Nz(Me.txtPermitExpires, ""))
    Me.cmdSave.Enabled = True
End Sub
