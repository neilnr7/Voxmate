param([switch]$PortableData, [switch]$SkipInstall, [string]$Python = 'python')
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
$buildPython = Join-Path $projectRoot '.build-venv\Scripts\python.exe'
function Check-Exit([string]$step) {
    if ($LASTEXITCODE -ne 0) { throw "$step failed (exit $LASTEXITCODE)." }
}
if (-not (Test-Path -LiteralPath $buildPython)) {
    & $Python -c "import sys, struct; assert sys.version_info[:2] == (3, 10) and struct.calcsize('P') == 8, 'Use CPython 3.10 x64'"
    Check-Exit 'Checking build Python'
    & $Python -m venv .build-venv
    Check-Exit 'Creating CPython 3.10 build environment'
}
if (-not $SkipInstall) {
    $requirements = 'packaging/requirements-build.txt'
    if (Test-Path -LiteralPath packaging/requirements-lock.txt) { $requirements = 'packaging/requirements-lock.txt' }
    & $buildPython -m pip install -r $requirements
    Check-Exit 'Installing build dependencies'
}
& $buildPython -m pip check
Check-Exit 'Dependency verification'
& $buildPython -m unittest discover -s tests -p 'test_packaging*.py'
Check-Exit 'Packaging tests'
& $buildPython -m unittest discover -s tests -p 'test_files*.py'
Check-Exit 'File management tests'
New-Item -ItemType Directory -Force -Path release | Out-Null
& $buildPython -m pip freeze | Set-Content -Encoding UTF8 release/requirements-resolved.txt
& $buildPython -m PyInstaller --noconfirm packaging/VoxMate.spec
Check-Exit 'Freezing VoxMate'
Copy-Item -LiteralPath packaging/PORTABLE_README.txt -Destination dist/VoxMate/README.txt
if ($PortableData) {
    New-Item -ItemType File -Force -Path dist/VoxMate/portable.flag | Out-Null
} else {
    $portableFlag = Join-Path $projectRoot 'dist\VoxMate\portable.flag'
    if (Test-Path -LiteralPath $portableFlag) { Remove-Item -LiteralPath $portableFlag }
}
# tar supports large distributions that exceed Compress-Archive's file-size limit.
& tar.exe -a -c -f release/VoxMate-Windows-x64.zip -C dist VoxMate
Check-Exit 'Creating portable archive'
Get-FileHash -Algorithm SHA256 -LiteralPath release/VoxMate-Windows-x64.zip |
    Format-List | Out-File -Encoding UTF8 release/VoxMate-Windows-x64.sha256.txt
Write-Host 'Ready: release\VoxMate-Windows-x64.zip'
exit 0
