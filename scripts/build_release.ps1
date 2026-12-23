<#
.SYNOPSIS
    Build a clean, portable MotoShop release for Windows x64.

.DESCRIPTION
    Run on the DEVELOPER computer with internet access (only needed the first
    time to build the runtime). Produces:

        dist\MotoShop\                      clean portable folder
        dist\MotoShop-v<version>-win64.zip  ZIP to send to the client
        dist\MotoShop-Update-v<version>.zip update package (with -Update)

    The release contains only what the client needs: launcher files, app code,
    templates, compiled CSS, local static files, collected static files, the
    bundled Python runtime and README.txt. It never contains the development
    database, .git, node_modules, tests, __pycache__ or virtual environments.

.PARAMETER Update
    Also build an update ZIP containing only update\app and update\runtime.

.PARAMETER SkipRuntimeBuild
    Do not run scripts\build_runtime.ps1 (runtime\Python must already exist).

.PARAMETER SkipTests
    Do not run the Django test suite before packaging.
#>
param(
    [switch]$Update,
    [switch]$SkipRuntimeBuild,
    [switch]$SkipTests
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

function Copy-Tree {
    param([string]$Source, [string]$Destination, [string[]]$ExcludeDirs = @(), [string[]]$ExcludeFiles = @())
    New-Item -ItemType Directory -Force -Path $Destination | Out-Null
    $args = @($Source, $Destination, "/E", "/NFL", "/NDL", "/NJH", "/NJS", "/NP", "/R:2", "/W:1")
    if ($ExcludeDirs.Count -gt 0) { $args += "/XD"; $args += $ExcludeDirs }
    if ($ExcludeFiles.Count -gt 0) { $args += "/XF"; $args += $ExcludeFiles }
    & robocopy @args | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "robocopy failed ($LASTEXITCODE) copying $Source to $Destination" }
}

function New-ZipFromDirectory {
    param([string]$Source, [string]$Destination, [bool]$IncludeBaseDirectory = $true)
    if (Test-Path $Destination) { Remove-Item -Force $Destination }
    $zipScript = Join-Path $PSScriptRoot "make_zip.py"
    if ($IncludeBaseDirectory) {
        $baseName = Split-Path $Source -Leaf
        & $RuntimePython $zipScript $Source $Destination "--base-name" $baseName
    } else {
        & $RuntimePython $zipScript $Source $Destination
    }
    if ($LASTEXITCODE -ne 0) { throw "ZIP creation failed: $Destination" }
}

$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$AppDir = Join-Path $ProjectRoot "app"
$RuntimeDir = Join-Path $ProjectRoot "runtime"
$RuntimePython = Join-Path $RuntimeDir "Python\python.exe"
$DistRoot = Join-Path $ProjectRoot "dist"
$ReleaseDir = Join-Path $DistRoot "MotoShop"
$VersionFile = Join-Path $AppDir "apps\core\version.py"
$versionMatch = Select-String -Path $VersionFile -Pattern 'APP_VERSION\s*=\s*"([^"]+)"' | Select-Object -First 1
if (-not $versionMatch) { throw "Could not read APP_VERSION from $VersionFile" }
$Version = $versionMatch.Matches[0].Groups[1].Value

if (-not $SkipRuntimeBuild) {
    Write-Host "== Step 1: bundled Python runtime =="
    & (Join-Path $PSScriptRoot "build_runtime.ps1")
    if ($LASTEXITCODE -ne 0) { throw "Runtime build failed." }
}
if (-not (Test-Path $RuntimePython)) {
    throw "Bundled runtime is missing: $RuntimePython. Run scripts\build_runtime.ps1 first."
}

if (-not $SkipTests) {
    Write-Host ""
    Write-Host "== Step 2: tests and Django checks =="
    Push-Location $AppDir
    try {
        & $RuntimePython "manage.py" "check"
        if ($LASTEXITCODE -ne 0) { throw "Django check failed." }
        & $RuntimePython "manage.py" "makemigrations" "--check" "--dry-run" | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "Model changes are missing migrations." }
        & $RuntimePython "manage.py" "test"
        if ($LASTEXITCODE -ne 0) { throw "Tests failed. Release was not built." }
    } finally {
        Pop-Location
    }
}

Write-Host ""
Write-Host "== Step 3: collect static files =="
Push-Location $ProjectRoot
try {
    $oldDebug = $env:DJANGO_DEBUG
    $env:DJANGO_DEBUG = "0"
    & $RuntimePython "app\manage.py" "collectstatic" "--noinput" "--clear"
    if ($LASTEXITCODE -ne 0) { throw "collectstatic failed." }
} finally {
    if ($null -eq $oldDebug) { Remove-Item Env:DJANGO_DEBUG -ErrorAction SilentlyContinue } else { $env:DJANGO_DEBUG = $oldDebug }
    Pop-Location
}

Write-Host ""
Write-Host "== Step 4: assemble clean release folder =="
New-Item -ItemType Directory -Force -Path $DistRoot | Out-Null
if (Test-Path $ReleaseDir) { Remove-Item -Recurse -Force $ReleaseDir }
New-Item -ItemType Directory -Force -Path $ReleaseDir | Out-Null

$RootFiles = @(
    "launch_motoshop.bat",
    "launcher.py",
    "restore_backup.bat",
    "update_motoshop.bat",
    "README.txt",
    "THIRD_PARTY_NOTICES.md"
)
foreach ($file in $RootFiles) {
    $source = Join-Path $ProjectRoot $file
    if (-not (Test-Path $source)) { throw "Required release file is missing: $file" }
    Copy-Item -Path $source -Destination $ReleaseDir -Force
}

# Copy the application without development files, tests, caches or databases.
$ReleaseApp = Join-Path $ReleaseDir "app"
Copy-Tree -Source $AppDir -Destination $ReleaseApp `
    -ExcludeDirs @("__pycache__", ".pytest_cache", "venv", ".venv", "node_modules", "database", "tests") `
    -ExcludeFiles @("tests.py", "test_*.py", "*.pyc", "*.pyo", "*.sqlite3", "*.sqlite3-journal", "*.sqlite3-wal", "*.sqlite3-shm", ".env*")

$ReleaseRuntime = Join-Path $ReleaseDir "runtime"
Copy-Tree -Source $RuntimeDir -Destination $ReleaseRuntime `
    -ExcludeDirs @("__pycache__", ".pytest_cache") `
    -ExcludeFiles @("*.sqlite3", "*.sqlite3-journal", "*.sqlite3-wal", "*.sqlite3-shm")

# Empty data folder: the client database is created on first launch.
New-Item -ItemType Directory -Force -Path (Join-Path $ReleaseDir "data\backups") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $ReleaseDir "data\logs") | Out-Null

Write-Host ""
Write-Host "== Step 5: verify no development files leaked into the release =="
$Forbidden = @(
    "DEVELOPMENT",
    ".git",
    ".github",
    ".freebuff",
    "node_modules",
    "app\database",
    "app\apps\core\test_storage.py",
    "app\apps\core\test_launcher.py",
    "app\apps\core\test_production.py",
    "app\apps\core\test_updater.py",
    "app\config\__pycache__",
    "data\db.sqlite3",
    "data\secret_key.txt"
)
foreach ($item in $Forbidden) {
    $candidate = Join-Path $ReleaseDir $item
    if (Test-Path $candidate) { throw "Release contains a forbidden development file: $item" }
}
$leftoverTests = Get-ChildItem -Path (Join-Path $ReleaseDir "app") -Recurse -File -Force | Where-Object {
    $_.Name -eq "tests.py" -or $_.Name -like "test_*.py"
}
if ($leftoverTests) { throw "Release still contains test files." }
$leftoverDb = Get-ChildItem -Path $ReleaseDir -Recurse -File -Force | Where-Object {
    $_.Extension -in @(".sqlite3", ".sqlite3-wal", ".sqlite3-shm", ".sqlite3-journal")
}
if ($leftoverDb) { throw "Release contains a database file." }
if (-not (Test-Path (Join-Path $ReleaseDir "app\staticfiles\css\output.css"))) {
    throw "Release is missing collected static files (app\staticfiles\css\output.css)."
}
foreach ($required in @("app\manage.py", "app\serve.py", "app\requirements.txt", "runtime\Python\python.exe")) {
    if (-not (Test-Path (Join-Path $ReleaseDir $required))) { throw "Release is missing $required" }
}

Write-Host ""
Write-Host "== Step 6: create release ZIP =="
$ReleaseZip = Join-Path $DistRoot "MotoShop-v$Version-win64.zip"
if (Test-Path $ReleaseZip) { Remove-Item -Force $ReleaseZip }
New-ZipFromDirectory -Source $ReleaseDir -Destination $ReleaseZip -IncludeBaseDirectory $true
if (-not (Test-Path $ReleaseZip)) { throw "Release ZIP was not created." }

if ($Update) {
    Write-Host ""
    Write-Host "== Step 7: create update ZIP =="
    $UpdateStage = Join-Path $DistRoot "update-stage"
    if (Test-Path $UpdateStage) { Remove-Item -Recurse -Force $UpdateStage }
    $UpdatePayload = Join-Path $UpdateStage "update"
    New-Item -ItemType Directory -Force -Path $UpdatePayload | Out-Null
    Copy-Tree -Source $ReleaseApp -Destination (Join-Path $UpdatePayload "app")
    Copy-Tree -Source $ReleaseRuntime -Destination (Join-Path $UpdatePayload "runtime")
    $UpdateZip = Join-Path $DistRoot "MotoShop-Update-v$Version.zip"
    if (Test-Path $UpdateZip) { Remove-Item -Force $UpdateZip }
    # Archive the "update" folder itself so extracting into the MotoShop folder
    # creates MotoShop\update\app and MotoShop\update\runtime.
    New-ZipFromDirectory -Source $UpdatePayload -Destination $UpdateZip -IncludeBaseDirectory $true
    Remove-Item -Recurse -Force $UpdateStage
    Write-Host "Update ZIP: $UpdateZip"
}

Write-Host ""
Write-Host "Release folder: $ReleaseDir"
Write-Host "Release ZIP:    $ReleaseZip"
Write-Host "Version:        $Version"
Write-Host "Release size:   $([math]::Round((Get-ChildItem -Recurse -File $ReleaseDir | Measure-Object Length -Sum).Sum / 1MB, 1)) MB"
