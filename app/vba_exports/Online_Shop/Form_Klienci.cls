Attribute VB_Name = "Form_Klienci"
Attribute VB_Base = "0{3F0A60A4-2C18-403B-A70D-6E58151B2048}"
Attribute VB_GlobalNameSpace = False
Attribute VB_Creatable = True
Attribute VB_PredeclaredId = True
Attribute VB_Exposed = False
Attribute VB_TemplateDerived = False
Attribute VB_Customizable = False


Private Sub Polecenie58_Click()
    ' clear the cart
    Dim id As String
    id = Me.id_klienta.Value
    
    DoCmd.RunSQL ("DELETE FROM Koszyk where id_klienta=" & id)
    
    Me.Produkty_w_koszyku_podformularz.Requery
End Sub

