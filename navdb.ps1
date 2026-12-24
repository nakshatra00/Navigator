$ErrorActionPreference = 'Stop'
$navPython = Get-Command python -ErrorAction SilentlyContinue
if ($env:NAVDB_PYTHON) {
    $navPythonPath = $env:NAVDB_PYTHON
} elseif (Test-Path -LiteralPath (Join-Path $PSScriptRoot '.venv/Scripts/python.exe')) {
    $navPythonPath = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
} elseif ($navPython) {
    $navPythonPath = $navPython.Source
} else {
    $navNode = Get-Command node -ErrorAction SilentlyContinue
    if ($navNode) {
        $navDependencyRoot = Split-Path (Split-Path (Split-Path $navNode.Source -Parent) -Parent) -Parent
        $navPythonPath = Join-Path $navDependencyRoot 'python/python.exe'
    }
    if (-not $navPythonPath -or -not (Test-Path -LiteralPath $navPythonPath)) { throw 'Python 3.11+ is required. Install Python or set NAVDB_PYTHON to its executable.' }
}
$navPreviousPythonPath = $env:PYTHONPATH
try {
    $env:PYTHONPATH = Join-Path $PSScriptRoot 'src'
    & $navPythonPath -m navdb @args
    $navExitCode = $LASTEXITCODE
} finally {
    $env:PYTHONPATH = $navPreviousPythonPath
}
exit $navExitCode
