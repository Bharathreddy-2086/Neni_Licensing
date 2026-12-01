Attribute VB_Name = "Form_BazaDanych"
Attribute VB_Base = "0{618A519C-559D-49A9-A2E7-37AD7CE00358}"
Attribute VB_GlobalNameSpace = False
Attribute VB_Creatable = True
Attribute VB_PredeclaredId = True
Attribute VB_Exposed = False
Attribute VB_TemplateDerived = False
Attribute VB_Customizable = False
Option Compare Database

Private Sub Form_Activate()
    Me.Requery
    Me.Tekst28.Requery
End Sub

