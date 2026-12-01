Attribute VB_Name = "Form_006_Dialogbox_Examples_frm"
Attribute VB_Base = "0{3374FE1A-4C17-4589-B8D3-0595C8C9B5E3}"
Attribute VB_GlobalNameSpace = False
Attribute VB_Creatable = True
Attribute VB_PredeclaredId = True
Attribute VB_Exposed = False
Attribute VB_TemplateDerived = False
Attribute VB_Customizable = False
Option Compare Database
Option Explicit

Private Sub cmdBrowse_Click()

    Me.txtDir.Value = GetDirectory("Please Select a directory", Me)

End Sub

Private Sub cmdClose_Click()
On Error Resume Next

    DoCmd.Close

End Sub

Private Sub cmdDBBrowse_Click()

    Me.txtDB.Value = FindFile(, , "Database Files", "*.mdb")

End Sub

Private Sub cmdXLBrowse_Click()

    Me.txtXLFIle.Value = FindFile()

End Sub

