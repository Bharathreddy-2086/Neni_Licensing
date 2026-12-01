Attribute VB_Name = "Form_Formularze"
Attribute VB_Base = "0{C063683C-CE04-4D6C-BCB7-9741FC6670C5}"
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

