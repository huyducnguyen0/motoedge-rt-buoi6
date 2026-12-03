param(
    [Parameter(Mandatory=$true)][string]$InputDocx,
    [Parameter(Mandatory=$true)][string]$OutputPdf
)

$ErrorActionPreference = 'Stop'
$inputPath = (Resolve-Path -LiteralPath $InputDocx).Path
$outputPath = [IO.Path]::GetFullPath($OutputPdf)
$word = $null
$document = $null
$ownsInstance = $false
$doNotSave = 0
try {
    $word = New-Object -ComObject Word.Application
    $ownsInstance = $word.Documents.Count -eq 0
    if (-not $ownsInstance) { throw 'Word returned an existing document instance. Conversion stopped.' }
    $word.Visible = $false
    $word.DisplayAlerts = 0
    $document = $word.Documents.Open($inputPath, $false, $true)
    $document.ExportAsFixedFormat($outputPath,17)
    Write-Output $outputPath
} finally {
    if ($document) {
        $document.Close([ref]$doNotSave)
        [void][Runtime.InteropServices.Marshal]::ReleaseComObject($document)
    }
    if ($word) {
        if ($ownsInstance) { $word.Quit([ref]$doNotSave) }
        [void][Runtime.InteropServices.Marshal]::ReleaseComObject($word)
    }
}
