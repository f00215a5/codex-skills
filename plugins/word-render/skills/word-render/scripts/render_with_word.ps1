<#
.SYNOPSIS
  Verify Microsoft Word rendering support and render a DOCX to PDF and PNGs.

.DESCRIPTION
  CheckOnly exports a throwaway PDF. A real job uses the read-only source
  export itself as the capability check, then makes PNGs with pdftoppm.
#>
[CmdletBinding()]
param(
  [Parameter()]
  [string]$InputPath,

  [Parameter()]
  [string]$OutputDir,

  [Parameter()]
  [string]$PdfToPpmPath,

  [Parameter()]
  [string]$WorkDir,

  [ValidateRange(72, 600)]
  [int]$Dpi = 180,

  [switch]$EmitPdf,

  [switch]$CheckOnly
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Resolve-ToolPath {
  param(
    [Parameter(Mandatory)][string]$Name,
    [string]$ExplicitPath
  )

  if ($ExplicitPath) {
    if (-not (Test-Path -LiteralPath $ExplicitPath -PathType Leaf)) {
      throw "The specified $Name path does not exist: $ExplicitPath"
    }
    $toolPath = (Resolve-Path -LiteralPath $ExplicitPath).Path
  }
  else {
    $command = Get-Command -Name $Name -ErrorAction SilentlyContinue
    if (-not $command) { return $null }
    $toolPath = $command.Source
  }

  # Codex's pdftoppm.cmd wrapper can fail even though its bundled EXE is usable.
  if ($Name -eq 'pdftoppm' -and [IO.Path]::GetExtension($toolPath) -ieq '.cmd') {
    $dependencyRoot = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $toolPath))
    $bundledExe = Join-Path $dependencyRoot 'native\poppler\Library\bin\pdftoppm.exe'
    if (Test-Path -LiteralPath $bundledExe -PathType Leaf) {
      return (Resolve-Path -LiteralPath $bundledExe).Path
    }
  }
  return $toolPath
}

function Release-ComObject {
  param($ComObject)
  if ($null -ne $ComObject) {
    try { [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($ComObject) } catch { }
  }
}

function Resolve-WordWorkDirectory {
  param([string]$RequestedWorkDirectory)

  if ([string]::IsNullOrWhiteSpace($RequestedWorkDirectory)) { return $null }
  try {
    $fullPath = [IO.Path]::GetFullPath($RequestedWorkDirectory)
    return [IO.Directory]::CreateDirectory($fullPath).FullName
  }
  catch {
    throw "WORD_WORK_DIR_UNAVAILABLE: $($_.Exception.Message)"
  }
}

function Test-WordPdfExport {
  param([string]$WorkDirectory)

  $word = $null
  $document = $null
  $probeRoot = if ($WorkDirectory) { $WorkDirectory } else { [IO.Path]::GetTempPath() }
  $probeDirectory = Join-Path $probeRoot ("codex-word-probe-" + [guid]::NewGuid().ToString('N'))
  $probePdf = Join-Path $probeDirectory 'probe.pdf'

  try {
    New-Item -ItemType Directory -Path $probeDirectory | Out-Null
    $word = New-Object -ComObject Word.Application
    $word.Visible = $false
    $word.DisplayAlerts = 0
    try { $word.AutomationSecurity = 3 } catch { }

    $document = $word.Documents.Add()
    $document.Content.Text = 'Codex Word renderer capability probe.'
    # wdExportFormatPDF = 17
    $document.ExportAsFixedFormat($probePdf, 17)
    if (-not (Test-Path -LiteralPath $probePdf -PathType Leaf) -or (Get-Item -LiteralPath $probePdf).Length -le 0) {
      throw 'Word did not create a non-empty PDF during the capability probe.'
    }

    return [PSCustomObject]@{ Available = $true; Version = [string]$word.Version; Reason = $null; ReasonCode = $null }
  }
  catch {
    $reasonCode = if ($_.Exception.Message -like '*WORD_WORK_DIR_UNAVAILABLE*') { 'WORK_DIR_UNAVAILABLE' } else { 'WORD_AUTOMATION_UNAVAILABLE' }
    return [PSCustomObject]@{ Available = $false; Version = $null; Reason = $_.Exception.Message; ReasonCode = $reasonCode }
  }
  finally {
    if ($null -ne $document) {
      try { $document.Close($false) } catch { }
      Release-ComObject $document
    }
    if ($null -ne $word) {
      try { $word.Quit() } catch { }
      Release-ComObject $word
    }
    if (Test-Path -LiteralPath $probeDirectory) {
      Remove-Item -LiteralPath $probeDirectory -Recurse -Force
    }
  }
}

function Export-DocxToPdfWithWord {
  param(
    [Parameter(Mandatory)][string]$SourcePath,
    [Parameter(Mandatory)][string]$PdfPath
  )

  $word = $null
  $document = $null
  try {
    $word = New-Object -ComObject Word.Application
    $word.Visible = $false
    $word.DisplayAlerts = 0
    try { $word.AutomationSecurity = 3 } catch { }

    # ConfirmConversions=false, ReadOnly=true, AddToRecentFiles=false
    $document = $word.Documents.Open($SourcePath, $false, $true, $false)
    [void]$document.ExportAsFixedFormat($PdfPath, 17)
    if (-not (Test-Path -LiteralPath $PdfPath -PathType Leaf) -or (Get-Item -LiteralPath $PdfPath).Length -le 0) {
      throw 'Word did not create a non-empty PDF.'
    }
    return [string]$word.Version
  }
  finally {
    if ($null -ne $document) {
      try { $document.Close($false) } catch { }
      Release-ComObject $document
    }
    if ($null -ne $word) {
      try { $word.Quit() } catch { }
      Release-ComObject $word
    }
  }
}

function Convert-PdfToPng {
  param(
    [Parameter(Mandatory)][string]$PdfPath,
    [Parameter(Mandatory)][string]$OutputDirectory,
    [Parameter(Mandatory)][string]$ConverterPath,
    [Parameter(Mandatory)][int]$Resolution
  )

  & $ConverterPath '-png' '-r' $Resolution $PdfPath (Join-Path $OutputDirectory 'page')
  if ($LASTEXITCODE -ne 0) { throw "pdftoppm failed with exit code $LASTEXITCODE." }

  $pages = @(Get-ChildItem -LiteralPath $OutputDirectory -Filter 'page-*.png' | Sort-Object Name)
  if ($pages.Count -eq 0) { throw 'pdftoppm completed but did not create page PNGs.' }
  return $pages
}

$isWindowsPlatform = $env:OS -eq 'Windows_NT'
if (-not $isWindowsPlatform) {
  $result = [PSCustomObject]@{
    WordPdfExport = $false
    WordPngRender = $false
    WordVersion = $null
    Reason = 'Microsoft Word COM rendering is supported only on Windows.'
    ReasonCode = 'UNSUPPORTED_PLATFORM'
  }
  if ($CheckOnly) { $result | ConvertTo-Json -Compress; exit 0 }
  throw $result.Reason
}

$pdfToPpm = Resolve-ToolPath -Name 'pdftoppm' -ExplicitPath $PdfToPpmPath
$resolvedWorkDir = $null
try {
  $resolvedWorkDir = Resolve-WordWorkDirectory -RequestedWorkDirectory $WorkDir
}
catch {
  if ($CheckOnly) {
    [PSCustomObject]@{
      WordPdfExport = $false
      WordPngRender = $false
      WordVersion = $null
      PdfToPpmPath = $pdfToPpm
      Reason = $_.Exception.Message
      ReasonCode = 'WORK_DIR_UNAVAILABLE'
      WorkDir = $WorkDir
    } | ConvertTo-Json -Compress
    exit 0
  }
  throw
}
if (-not $pdfToPpm) {
  if (-not $CheckOnly) { throw 'PDF_CONVERTER_UNAVAILABLE: pdftoppm was not found.' }
  [PSCustomObject]@{
    WordPdfExport = $null
    WordPngRender = $false
    WordVersion = $null
    PdfToPpmPath = $null
    Reason = 'pdftoppm was not found.'
    ReasonCode = 'PDF_CONVERTER_UNAVAILABLE'
    WorkDir = $resolvedWorkDir
  } | ConvertTo-Json -Compress
  exit 0
}
if ($CheckOnly) {
  $wordStatus = Test-WordPdfExport -WorkDirectory $resolvedWorkDir
  [PSCustomObject]@{
    WordPdfExport = $wordStatus.Available
    WordPngRender = $wordStatus.Available
    WordVersion = $wordStatus.Version
    PdfToPpmPath = $pdfToPpm
    Reason = $wordStatus.Reason
    ReasonCode = $wordStatus.ReasonCode
    WorkDir = $resolvedWorkDir
  } | ConvertTo-Json -Compress
  exit 0
}

if (-not $InputPath) { throw 'InputPath is required unless -CheckOnly is used.' }

$sourcePath = (Resolve-Path -LiteralPath $InputPath).Path
$stem = [IO.Path]::GetFileNameWithoutExtension($sourcePath)
if (-not $OutputDir) { $OutputDir = Join-Path (Split-Path -Parent $sourcePath) $stem }
$renderDirectory = [IO.Path]::GetFullPath($OutputDir)
New-Item -ItemType Directory -Force -Path $renderDirectory | Out-Null
$pdfPath = Join-Path $renderDirectory ($stem + '.pdf')
$wordSourcePath = $sourcePath
$wordPdfPath = $pdfPath
$jobDirectory = $null

try {
  if ($resolvedWorkDir) {
    $jobDirectory = Join-Path $resolvedWorkDir ("codex-word-job-" + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $jobDirectory | Out-Null
    $wordSourcePath = Join-Path $jobDirectory ([IO.Path]::GetFileName($sourcePath))
    $wordPdfPath = Join-Path $jobDirectory ($stem + '.pdf')
    Copy-Item -LiteralPath $sourcePath -Destination $wordSourcePath -Force
  }

  $wordVersion = Export-DocxToPdfWithWord -SourcePath $wordSourcePath -PdfPath $wordPdfPath
  $pages = @(Convert-PdfToPng -PdfPath $wordPdfPath -OutputDirectory $renderDirectory -ConverterPath $pdfToPpm -Resolution $Dpi)
  if ($EmitPdf -and $resolvedWorkDir) { Copy-Item -LiteralPath $wordPdfPath -Destination $pdfPath -Force }

  $evidence = [PSCustomObject]@{
    Renderer = 'word'
    WordVersion = $wordVersion
    Source = $sourcePath
    SourceSha256 = (Get-FileHash -LiteralPath $sourcePath -Algorithm SHA256).Hash
    Pdf = if ($EmitPdf) { $pdfPath } else { $null }
    PageCount = $pages.Count
    Pages = @($pages.FullName)
    WorkDir = $resolvedWorkDir
  }
  $evidence | ConvertTo-Json -Depth 3 | Set-Content -LiteralPath (Join-Path $renderDirectory 'render-evidence.json') -Encoding utf8
  if (-not $EmitPdf -and -not $resolvedWorkDir) { Remove-Item -LiteralPath $pdfPath -Force }
  $evidence | ConvertTo-Json -Depth 3
}
finally {
  if ($jobDirectory -and (Test-Path -LiteralPath $jobDirectory)) {
    Remove-Item -LiteralPath $jobDirectory -Recurse -Force
  }
}
