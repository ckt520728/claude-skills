# Render a .docx to PDF with Microsoft Word (no LibreOffice needed) and report the page count.
# Usage: powershell -File render_check.ps1 -Docx "C:\path\brief.docx" -Pdf "C:\temp\brief.pdf"
# Then build a contact sheet: python -c "import fitz;d=fitz.open(r'C:\temp\brief.pdf');[d[i].get_pixmap(dpi=40).save(f'q{i}.png') for i in range(len(d))]"
param([Parameter(Mandatory)][string]$Docx, [Parameter(Mandatory)][string]$Pdf)
$w = New-Object -ComObject Word.Application
$w.Visible = $false
try {
    $d = $w.Documents.Open($Docx, $false, $true)   # ConfirmConversions=false, ReadOnly=true
    $d.ExportAsFixedFormat($Pdf, 17)                # 17 = wdExportFormatPDF
    "pages=" + $d.ComputeStatistics(2)              # 2 = wdStatisticPages
    $d.Close($false)
} finally { $w.Quit() }
