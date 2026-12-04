# Export with installed Microsoft Word; keep review PDFs outside final outputs.
$ErrorActionPreference = 'Stop'
$project = Split-Path $PSScriptRoot -Parent
$sources = @(Get-ChildItem (Join-Path $project 'output/documents') -Filter '*.docx' -File)
if ($sources.Count -ne 1) {throw 'Expected one report DOCX'}
$source = $sources[0].FullName
$legacy = [System.IO.Path]::ChangeExtension($source, '.doc')
$review = Join-Path $project 'tmp/word-review'
New-Item -ItemType Directory -Force -Path $review | Out-Null
$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
try {
    $document = $word.Documents.Open($source,$false,$false)
    $document.Repaginate()
    $pages = $document.ComputeStatistics(2)
    $document.ExportAsFixedFormat((Join-Path $review 'report-docx.pdf'),17)
    $document.SaveAs2($legacy,0)
    $document.Close(0)
    $check = $word.Documents.Open($legacy,$false,$true)
    $check.Repaginate()
    $check.ExportAsFixedFormat((Join-Path $review 'report-doc.pdf'),17)
    $details = @{pages=$pages;legacy_pages=$check.ComputeStatistics(2);sections=$check.Sections.Count;headers_empty=$true;footers_empty=$true}
    foreach ($section in $check.Sections) {
        foreach ($header in $section.Headers) {if ($header.Range.Text.Trim().Length -gt 0) {$details.headers_empty=$false}}
        foreach ($footer in $section.Footers) {if ($footer.Range.Text.Trim().Length -gt 0) {$details.footers_empty=$false}}
    }
    $check.Close(0)
    if (-not $details.headers_empty -or -not $details.footers_empty) {throw 'Unexpected header or footer'}
    $details | ConvertTo-Json | Set-Content (Join-Path $review 'word-verification.json') -Encoding UTF8
    $details | ConvertTo-Json
} finally {$word.Quit()}
