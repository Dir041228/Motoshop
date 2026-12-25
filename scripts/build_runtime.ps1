<#
.SYNOPSIS
    Build the bundled portable Python runtime for MotoShop (Windows x64).

.DESCRIPTION
    Runs on a DEVELOPER computer with internet access. Downloads the official
    Python embeddable ZIP from python.org, extracts it to runtime\Python, writes
    a ._pth file that adds the local packages and the app folder, and installs
    the exact packages from app\requirements.txt with pip --target.

    It also prepares the native libraries used by WeasyPrint for offline PDF
    reports: Pango/GTK/HarfBuzz/fontconfig DLLs in runtime\gtk\bin and a local
    fontconfig configuration. These native DLLs are copied from the same pinned
    GTK runtime package to avoid mixing incompatible native-library builds.

    The client computer does NOT need internet access, Python, pip, Node.js,
    GTK or administrator rights. It only uses the files in runtime\.

.PARAMETER PythonVersion
    Full Python version of the embeddable ZIP (default 3.13.15).

.PARAMETER Force
    Rebuild even when a matching runtime is already present.
#>
param(
    [string]$PythonVersion = "3.13.15",
    [switch]$Force
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

try {
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
} catch { }

$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$RuntimeDir = Join-Path $ProjectRoot "runtime\Python"
$PythonExe = Join-Path $RuntimeDir "python.exe"
$RuntimeGtkDir = Join-Path $ProjectRoot "runtime\gtk"
$RuntimeGtkBin = Join-Path $RuntimeGtkDir "bin"
$RuntimeGtkFontsConf = Join-Path $RuntimeGtkDir "etc\fonts\fonts.conf"
$CacheDir = Join-Path $ProjectRoot "build\cache"
$Requirements = Join-Path $ProjectRoot "app\requirements.txt"

$GtkRuntimeUrl = "https://github.com/tschoonj/GTK-for-Windows-Runtime-Environment-Installer/releases/download/2022-01-04/gtk3-runtime-3.24.31-2022-01-04-ts-win64.exe"
$GtkRuntimeSha256 = "d05e1488ca0e6ffaabb579bbeb82113c099152ca4260ebc63084b0dd174d4558"

$SevenZipMsiUrl = "https://github.com/ip7z/7zip/releases/download/26.06/7z2606-x64.msi"
$SevenZipMsiSha256 = "6dc822569e777d9a3ecd5ffcbc22b55600af87e6c5d9810a64e8566cf5a4af9f"

if (-not (Test-Path $Requirements)) {
    throw "Requirements file not found: $Requirements"
}

$DjangoLine = Select-String -Path $Requirements -Pattern '^Django==([0-9.]+)' |
    Select-Object -First 1

if (-not $DjangoLine) {
    throw "Cannot find the Django== pin in app\requirements.txt"
}

$ExpectedDjango = $DjangoLine.Matches[0].Groups[1].Value

function Set-WeasyPrintEnv {
    $env:WEASYPRINT_DLL_DIRECTORIES = $RuntimeGtkBin

    if (Test-Path $RuntimeGtkFontsConf) {
        $env:FONTCONFIG_FILE = $RuntimeGtkFontsConf
    }
}

function Test-Runtime {
    if (-not (Test-Path $PythonExe)) {
        Write-Warning "Runtime Python executable is missing: $PythonExe"
        return $false
    }

    if (-not (Test-Path (Join-Path $RuntimeGtkBin "libpango-1.0-0.dll"))) {
        Write-Warning "Missing libpango-1.0-0.dll"
        return $false
    }

    if (-not (Test-Path (Join-Path $RuntimeGtkBin "libharfbuzz-0.dll"))) {
        Write-Warning "Missing libharfbuzz-0.dll"
        return $false
    }

    Set-WeasyPrintEnv

    $code = @'
import django
import sqlite3
import weasyprint

pdf = weasyprint.HTML(string="<p>runtime check</p>").write_pdf()
assert bytes(pdf[:5]) == b"%PDF-"
print(django.get_version())
'@

    try {
        $output = & $PythonExe -c $code 2>&1
        $exitCode = $LASTEXITCODE

        $version = (@($output) |
            ForEach-Object { "$_" } |
            Where-Object { $_ -match '^\d+\.\d+(\.\d+)?$' } |
            Select-Object -Last 1)

        Write-Host "Runtime verification:"
        Write-Host "  Python: $PythonExe"
        Write-Host "  Django detected: $version"
        Write-Host "  Django expected: $ExpectedDjango"
        Write-Host "  Python exit code: $exitCode"

        if ($exitCode -ne 0) {
            Write-Warning "Python PDF verification failed."
            $output | ForEach-Object { Write-Host "  $_" }
            return $false
        }

        if ($version -ne $ExpectedDjango) {
            Write-Warning "Django version does not match requirements.txt."
            return $false
        }

        return $true
    }
    catch {
        Write-Warning "Runtime verification exception: $_"
        return $false
    }
}


if ((Test-Runtime) -and -not $Force) {
    Write-Host "Bundled runtime is already present (Django $ExpectedDjango, WeasyPrint PDF ready). Use -Force to rebuild."
    exit 0
}

function Get-CachedFile {
    param(
        [string]$Url,
        [string]$FileName,
        [string]$Sha256
    )

    $path = Join-Path $CacheDir $FileName

    if (Test-Path $path) {
        $actual = (Get-FileHash -Path $path -Algorithm SHA256).Hash.ToLowerInvariant()

        if ($actual -eq $Sha256.ToLowerInvariant()) {
            return $path
        }

        Write-Warning "Cached $FileName has an unexpected checksum. Downloading again."
        Remove-Item -Force $path
    }

    Write-Host "Downloading $Url ..."
    Invoke-WebRequest -UseBasicParsing -Uri $Url -OutFile $path

    $actual = (Get-FileHash -Path $path -Algorithm SHA256).Hash.ToLowerInvariant()

    if ($actual -ne $Sha256.ToLowerInvariant()) {
        Remove-Item -Force $path -ErrorAction SilentlyContinue
        throw "Checksum mismatch for $FileName (expected $Sha256, got $actual)."
    }

    return $path
}

function Remove-FolderWithRetry {
    param([string]$Path)

    if (-not (Test-Path $Path)) {
        return
    }

    for ($i = 0; $i -lt 6; $i++) {
        try {
            Remove-Item -Recurse -Force $Path
            return
        } catch {
            Start-Sleep -Milliseconds 500

            if (-not (Test-Path $Path)) {
                return
            }
        }
    }

    throw "Could not remove the old folder: $Path"
}

$MajorMinor = ($PythonVersion -split '\.')[0..1] -join ''
$EmbedName = "python-$PythonVersion-embed-amd64.zip"
$EmbedUrl = "https://www.python.org/ftp/python/$PythonVersion/$EmbedName"

New-Item -ItemType Directory -Force -Path $CacheDir | Out-Null

$ZipPath = Join-Path $CacheDir $EmbedName

if (-not (Test-Path $ZipPath) -or (Get-Item $ZipPath).Length -lt 5000000) {
    Write-Host "Downloading $EmbedUrl ..."
    Invoke-WebRequest -UseBasicParsing -Uri $EmbedUrl -OutFile $ZipPath
}

if (-not (Test-Path $ZipPath) -or (Get-Item $ZipPath).Length -lt 5000000) {
    throw "Download failed or the Python embeddable ZIP is incomplete: $ZipPath"
}

Write-Host "Extracting Python $PythonVersion embeddable runtime ..."

$ExtractDir = Join-Path $CacheDir "extract-$PythonVersion"

if (Test-Path $ExtractDir) {
    Remove-Item -Recurse -Force $ExtractDir
}

Expand-Archive -Path $ZipPath -DestinationPath $ExtractDir -Force

$RuntimeParent = Split-Path $RuntimeDir -Parent
New-Item -ItemType Directory -Force -Path $RuntimeParent | Out-Null

Remove-FolderWithRetry -Path $RuntimeDir
New-Item -ItemType Directory -Force -Path $RuntimeDir | Out-Null

Copy-Item -Path (Join-Path $ExtractDir "*") -Destination $RuntimeDir -Recurse -Force

# Embeddable Python ignores site-packages and the current folder unless a
# ._pth file lists them. Add local packages, the app folder and import site.
$PthFile = Get-ChildItem -Path $RuntimeDir -Filter "python*._pth" |
    Select-Object -First 1

if (-not $PthFile) {
    throw "The embeddable runtime did not contain a ._pth file."
}

$PthContent = @"
python$MajorMinor.zip
.
Lib\site-packages
..\..\app
import site
"@

Set-Content -Path $PthFile.FullName -Value $PthContent -Encoding ASCII

Write-Host "Installing exact packages into runtime\Python\Lib\site-packages ..."

$SitePackages = Join-Path $RuntimeDir "Lib\site-packages"
New-Item -ItemType Directory -Force -Path $SitePackages | Out-Null

$DevPython = (Get-Command python -ErrorAction Stop).Source
$DevVersion = & $DevPython -c "import sys; print(str(sys.version_info[0]) + '.' + str(sys.version_info[1]))"
$ExpectedMajorMinor = (($PythonVersion -split '\.')[0..1]) -join '.'
$RuntimeAbi = "cp" + ($ExpectedMajorMinor -replace '\.', '')

if ($DevVersion.Trim() -ne $ExpectedMajorMinor) {
    Write-Warning "Developer Python is $DevVersion but the bundled runtime is $PythonVersion. Binary wheels are still required."
}

& $DevPython -m pip install `
    --disable-pip-version-check `
    --no-warn-script-location `
    --only-binary=:all: `
    --upgrade `
    --target $SitePackages `
    --python-version $ExpectedMajorMinor `
    --implementation cp `
    --abi $RuntimeAbi `
    --platform win_amd64 `
    -r $Requirements

if ($LASTEXITCODE -ne 0) {
    throw "pip install into the bundled runtime failed."
}

# Script entries are not created by --target. That is fine: the launcher runs
# python app\manage.py and python app\serve.py directly.

Write-Host "Preparing WeasyPrint native libraries (GTK/Pango/HarfBuzz DLLs) ..."

$SevenZipMsi = Get-CachedFile `
    -Url $SevenZipMsiUrl `
    -FileName "7z2606-x64.msi" `
    -Sha256 $SevenZipMsiSha256

$SevenZipDir = Join-Path $CacheDir "7z-msi"
$SevenZipExe = Join-Path $SevenZipDir "Files\7-Zip\7z.exe"

if (-not (Test-Path $SevenZipExe)) {
    Remove-FolderWithRetry -Path $SevenZipDir
    New-Item -ItemType Directory -Force -Path $SevenZipDir | Out-Null

    $msiArgs = @("/a", "`"$SevenZipMsi`"", "/qn", "TARGETDIR=`"$SevenZipDir`"")
    $msiProc = Start-Process -FilePath "msiexec.exe" -ArgumentList $msiArgs -Wait -PassThru

    if (-not (Test-Path $SevenZipExe)) {
        throw "Could not extract the 7-Zip helper (msiexec exit $($msiProc.ExitCode))."
    }
}

$GtkInstaller = Get-CachedFile `
    -Url $GtkRuntimeUrl `
    -FileName "gtk3-runtime-3.24.31-2022-01-04-ts-win64.exe" `
    -Sha256 $GtkRuntimeSha256

$GtkExtract = Join-Path $CacheDir "gtk3-extract"
$PangoDll = $null

if (Test-Path $GtkExtract) {
    $PangoDll = Get-ChildItem -Path $GtkExtract -Recurse -Filter "libpango-1.0-0.dll" -ErrorAction SilentlyContinue |
        Select-Object -First 1
}

if (-not $PangoDll) {
    Remove-FolderWithRetry -Path $GtkExtract
    New-Item -ItemType Directory -Force -Path $GtkExtract | Out-Null

    & $SevenZipExe "x" $GtkInstaller "-o$GtkExtract" "-y" | Out-Null

    if ($LASTEXITCODE -ne 0) {
        throw "Could not extract the GTK runtime installer."
    }

    $PangoDll = Get-ChildItem -Path $GtkExtract -Recurse -Filter "libpango-1.0-0.dll" -ErrorAction SilentlyContinue |
        Select-Object -First 1
}

if (-not $PangoDll) {
    throw "The GTK runtime extraction did not contain libpango-1.0-0.dll."
}

$GtkBinSource = $PangoDll.Directory.FullName

# Use the HarfBuzz DLL supplied by this same GTK runtime. Do not overwrite it
# with a DLL from a separate MSYS2 UCRT64 package.
$SourceHarfBuzz = Join-Path $GtkBinSource "libharfbuzz-0.dll"

if (-not (Test-Path $SourceHarfBuzz)) {
    throw "The GTK runtime does not contain libharfbuzz-0.dll: $SourceHarfBuzz"
}

Remove-FolderWithRetry -Path $RuntimeGtkDir
New-Item -ItemType Directory -Force -Path $RuntimeGtkBin | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $RuntimeGtkDir "etc") | Out-Null

$GtkDlls = @(
    "libbrotlicommon.dll",
    "libbrotlidec.dll",
    "libbz2-1.dll",
    "libdatrie-1.dll",
    "libexpat-1.dll",
    "libffi-7.dll",
    "libfontconfig-1.dll",
    "libfreetype-6.dll",
    "libfribidi-0.dll",
    "libgcc_s_seh-1.dll",
    "libgio-2.0-0.dll",
    "libglib-2.0-0.dll",
    "libgmodule-2.0-0.dll",
    "libgobject-2.0-0.dll",
    "libgraphite2.dll",
    "libharfbuzz-0.dll",
    "libiconv-2.dll",
    "libintl-8.dll",
    "libpango-1.0-0.dll",
    "libpangoft2-1.0-0.dll",
    "libpcre-1.dll",
    "libpng16-16.dll",
    "libstdc++-6.dll",
    "libthai-0.dll",
    "libwinpthread-1.dll",
    "zlib1.dll"
)

foreach ($dll in $GtkDlls) {
    $source = Join-Path $GtkBinSource $dll

    if (-not (Test-Path $source)) {
        throw "Missing GTK runtime file: $dll"
    }

    Copy-Item -Path $source -Destination $RuntimeGtkBin -Force
}

# Verify that the runtime copy is byte-for-byte identical to the GTK source.
$RuntimeHarfBuzz = Join-Path $RuntimeGtkBin "libharfbuzz-0.dll"
$RuntimeHarfBuzzHash = (Get-FileHash -Path $RuntimeHarfBuzz -Algorithm SHA256).Hash
$SourceHarfBuzzHash = (Get-FileHash -Path $SourceHarfBuzz -Algorithm SHA256).Hash

if ($RuntimeHarfBuzzHash -ne $SourceHarfBuzzHash) {
    throw "Runtime HarfBuzz DLL does not match the GTK source DLL."
}

Write-Host "GTK HarfBuzz DLL verified: $RuntimeHarfBuzzHash"

$FontsConfSource = Join-Path $GtkExtract "etc\fonts"

if (-not (Test-Path (Join-Path $FontsConfSource "fonts.conf"))) {
    throw "The GTK runtime extraction did not contain etc\fonts\fonts.conf."
}

Copy-Item -Path $FontsConfSource -Destination (Join-Path $RuntimeGtkDir "etc") -Recurse -Force

$GtkLicense = Get-ChildItem -Path $GtkExtract -Recurse -Filter "license.txt" -ErrorAction SilentlyContinue |
    Where-Object { $_.FullName -like "*gtk3-runtime*" } |
    Select-Object -First 1

if ($GtkLicense) {
    Copy-Item -Path $GtkLicense.FullName -Destination (Join-Path $RuntimeGtkDir "LICENSE-gtk-runtime.txt") -Force
}

Write-Host "Verifying the bundled runtime ..."

Set-WeasyPrintEnv

$VerifyScript = Join-Path $CacheDir "verify_runtime.py"

$VerifyCode = @'
import sys
import django, waitress, whitenoise, sqlite3, tzdata, asgiref, sqlparse
import weasyprint, pydyf, cffi, tinycss2, cssselect2, pyphen, tinyhtml5
from fontTools.ttLib import TTFont
from PIL import Image
from weasyprint import HTML
from weasyprint.text.fonts import FontConfiguration

conn = sqlite3.connect(":memory:")
conn.execute("create table check_table (value text)")
conn.execute("insert into check_table values ('ok')")
assert conn.execute("select value from check_table").fetchone()[0] == "ok"
conn.close()

pdf = HTML(string="<p>runtime pdf check</p>").write_pdf()
assert bytes(pdf[:5]) == b"%PDF-" and len(pdf) > 500
print("python=" + sys.version.split()[0])
print("django=" + django.get_version())
print("weasyprint=" + weasyprint.__version__)
print("pdf=" + str(len(pdf)))
print("sqlite=" + sqlite3.sqlite_version)
print("prefix=" + sys.prefix)
'@

Set-Content -Path $VerifyScript -Value $VerifyCode -Encoding ASCII

try {
    $Output = & $PythonExe $VerifyScript
    $VerifyExit = $LASTEXITCODE
} finally {
    Remove-Item -Force $VerifyScript -ErrorAction SilentlyContinue
}

if ($VerifyExit -ne 0) {
    throw "Bundled runtime verification failed."
}

$Output | ForEach-Object {
    Write-Host "  $_"
}

$PrefixLine = $Output |
    Where-Object { $_ -like "prefix=*" } |
    Select-Object -First 1

$ExpectedPrefix = (Resolve-Path $RuntimeDir).Path

if ($PrefixLine -ne "prefix=$ExpectedPrefix") {
    throw "The bundled Python is not isolated to runtime\Python (prefix: $PrefixLine)."
}


Write-Host ""
Write-Host "Bundled runtime ready: $RuntimeDir"
Write-Host "Python $PythonVersion, Django $ExpectedDjango, Waitress, WhiteNoise, WeasyPrint, SQLite."
Write-Host "WeasyPrint native libraries: $RuntimeGtkBin"
