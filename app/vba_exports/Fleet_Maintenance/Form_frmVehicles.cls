VERSION 1.0 CLASS
BEGIN
  MultiUse = -1  'True
END
Attribute VB_Name = "Form_frmVehicles"
Attribute VB_GlobalNameSpace = False
Attribute VB_Creatable = True
Attribute VB_PredeclaredId = True
Attribute VB_Exposed = False
Option Compare Database
Option Explicit

Private Sub Form_Current()
    Me.lblDue.Visible = IsServiceDue(Nz(Me.VehicleID, 0))
    Me.lblReplace.Visible = ReplacementCandidate(Nz(Me.VehicleID, 0))
    Me.txtCostPerMile = Format(CostPerMile(Nz(Me.VehicleID, 0)), "$0.00")
End Sub

Private Sub cmdServiceDue_Click()
    BuildServiceDueList
    MsgBox "Service due list exported.", vbInformation
End Sub

Private Sub cmdAddService_Click()
    DoCmd.OpenForm "frmServiceEntry", , , , acFormAdd, , Me.VehicleID
End Sub

Private Sub cmdClose_Click()
    DoCmd.Close acForm, Me.Name
End Sub
