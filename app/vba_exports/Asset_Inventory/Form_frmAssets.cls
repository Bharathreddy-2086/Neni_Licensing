VERSION 1.0 CLASS
BEGIN
  MultiUse = -1  'True
END
Attribute VB_Name = "Form_frmAssets"
Attribute VB_GlobalNameSpace = False
Attribute VB_Creatable = True
Attribute VB_PredeclaredId = True
Attribute VB_Exposed = False
Option Compare Database
Option Explicit

Private Sub Form_Load()
    Me.Caption = "OMES asset inventory"
End Sub

Private Sub cmdFind_Click()
    Me.Filter = "AssetTag Like '*" & Me.txtSearch & "*'"
    Me.FilterOn = True
End Sub

Private Sub cmdClear_Click()
    Me.FilterOn = False
    Me.txtSearch = Null
End Sub

Private Sub cmdClose_Click()
    DoCmd.Close acForm, Me.Name
End Sub
