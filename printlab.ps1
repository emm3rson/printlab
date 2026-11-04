$ErrorActionPreference = 'Stop'
$pythonExe = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $pythonExe)) { throw 'Run .\setup.ps1 once before using printlab.' }
& $pythonExe -m printlab.cli @args
exit $LASTEXITCODE
