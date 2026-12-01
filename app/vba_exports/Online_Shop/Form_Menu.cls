Attribute VB_Name = "Form_Menu"
Attribute VB_Base = "0{D56AE4E1-0C23-4137-9458-B7499D99B2EB}"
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

