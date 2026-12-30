[CmdletBinding()]
param(
  [Parameter(Mandatory)]
  [string]$DocxPath
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$source = (Resolve-Path -LiteralPath $DocxPath).Path
$skillRoot = Split-Path -Parent $PSScriptRoot
$renderer = Join-Path $skillRoot 'scripts\render_with_word.ps1'
$outputDirectory = Join-Path ([IO.Path]::GetTempPath()) ("word-render-regression-" + [guid]::NewGuid().ToString('N'))

try {
  & $renderer -InputPath $source -OutputDir $outputDirectory -EmitPdf
  $evidencePath = Join-Path $outputDirectory 'render-evidence.json'
  if (-not (Test-Path -LiteralPath $evidencePath -PathType Leaf)) {
    throw 'Expected render-evidence.json was not written.'
  }

  $evidence = Get-Content -LiteralPath $evidencePath -Raw | ConvertFrom-Json
  if ($evidence.Renderer -ne 'word') {
    throw "Expected renderer 'word', got '$($evidence.Renderer)'."
  }
  if ($evidence.PageCount -lt 1) {
    throw 'Expected at least one rendered PNG page.'
  }
  if (@(Get-ChildItem -LiteralPath $outputDirectory -Filter 'page-*.png').Count -ne $evidence.PageCount) {
    throw 'PNG page count does not match render evidence.'
  }

  Write-Output "PASS: Word rendered $($evidence.PageCount) PNG page(s)."
}
finally {
  if (Test-Path -LiteralPath $outputDirectory) {
    Remove-Item -LiteralPath $outputDirectory -Recurse -Force
  }
}
