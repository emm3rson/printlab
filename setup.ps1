param([switch]$Cad, [switch]$Svg)
$ErrorActionPreference = 'Stop'
$repoRoot = $PSScriptRoot
$uvExe = (Get-Command uv -ErrorAction Stop).Source
$env:UV_CACHE_DIR = Join-Path $repoRoot '.cache\uv'
$env:UV_PYTHON_INSTALL_DIR = Join-Path $repoRoot '.runtime\python'
$statePath = Join-Path $repoRoot '.runtime\extras.json'
$extras = @()
if (Test-Path -LiteralPath $statePath) { $extras = @(Get-Content -LiteralPath $statePath -Raw | ConvertFrom-Json) }
if ($Cad) { $extras += 'cad' }
if ($Svg) { $extras += 'svg' }
$extras = @($extras | Sort-Object -Unique)
$argsList = @('sync','--locked','--project',$repoRoot)
foreach ($extra in $extras) { $argsList += @('--extra',$extra) }
& $uvExe @argsList
if ($LASTEXITCODE -ne 0) { throw 'Environment setup failed.' }
New-Item -ItemType Directory -Path (Split-Path $statePath) -Force | Out-Null
ConvertTo-Json -InputObject $extras | Set-Content -LiteralPath $statePath -Encoding utf8
& (Join-Path $repoRoot '.venv\Scripts\python.exe') -m printlab.cli doctor
exit $LASTEXITCODE
