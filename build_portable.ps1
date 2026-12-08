$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectRoot

$CacheDir = Join-Path $ProjectRoot '.packaging_cache'
$PythonZipUrl = 'https://www.python.org/ftp/python/3.11.9/python-3.11.9-embed-amd64.zip'
$PythonZipPath = Join-Path $CacheDir 'python-3.11.9-embed-amd64.zip'

$DistDir = Join-Path $ProjectRoot 'dist'
$OutDir = Join-Path $DistDir 'SPMS_Demo_Portable'
$ZipPath = Join-Path $DistDir 'SPMS_Demo_Portable.zip'
$PythonDir = Join-Path $OutDir 'python'
$SitePackagesDir = Join-Path $PythonDir 'Lib\site-packages'
$AppDir = Join-Path $OutDir 'app'
$VenvPip = Join-Path $ProjectRoot '.venv\Scripts\pip.exe'

if (-not (Test-Path $VenvPip)) {
    throw "Khong tim thay pip trong .venv tai: $VenvPip"
}

New-Item -ItemType Directory -Force -Path $CacheDir | Out-Null

if (-not (Test-Path $PythonZipPath)) {
    Write-Host "[1/6] Dang tai Python 3.11.9 Embeddable..."
    Invoke-WebRequest -Uri $PythonZipUrl -OutFile $PythonZipPath -UseBasicParsing
} else {
    Write-Host "[1/6] Da co san Python 3.11.9 Embeddable trong cache."
}

Write-Host "[2/6] Dang tao thu muc dong goi..."
if (Test-Path $OutDir) { Remove-Item -Recurse -Force $OutDir }
if (Test-Path $ZipPath) { Remove-Item -Force $ZipPath }
New-Item -ItemType Directory -Force -Path $PythonDir, $SitePackagesDir, $AppDir | Out-Null

Write-Host "[3/6] Dang giai nen Python Embeddable va cau hinh python311._pth..."
Expand-Archive -Path $PythonZipPath -DestinationPath $PythonDir -Force

$PthContent = @(
    'python311.zip'
    '.'
    'Lib\site-packages'
    '..\app'
    'import site'
)
Set-Content -Path (Join-Path $PythonDir 'python311._pth') -Value $PthContent -Encoding Ascii

Write-Host "[4/6] Dang cai dat Django, Waitress va WhiteNoise..."
& $VenvPip install --no-compile --upgrade --target $SitePackagesDir 'django==5.2.20' waitress whitenoise
if ($LASTEXITCODE -ne 0) {
    throw "Cai dat thu vien Python that bai (exit code $LASTEXITCODE)."
}

Write-Host "[5/6] Dang sao chep ma nguon, database va script khoi chay..."
Copy-Item -Path (Join-Path $ProjectRoot 'manage.py') -Destination $AppDir -Force
Copy-Item -Path (Join-Path $ProjectRoot 'db.sqlite3') -Destination $AppDir -Force
Copy-Item -Path (Join-Path $ProjectRoot 'spms_demo') -Destination (Join-Path $AppDir 'spms_demo') -Recurse -Force
Copy-Item -Path (Join-Path $ProjectRoot 'gate') -Destination (Join-Path $AppDir 'gate') -Recurse -Force
Copy-Item -Path (Join-Path $ProjectRoot 'packaging\launcher.py') -Destination (Join-Path $AppDir 'launcher.py') -Force

# Don sach __pycache__ va *.pyc trong ban dong goi
Get-ChildItem -Path $AppDir -Recurse -Directory -Filter '__pycache__' | Remove-Item -Recurse -Force
Get-ChildItem -Path $AppDir -Recurse -File -Filter '*.pyc' | Remove-Item -Force

Copy-Item -Path (Join-Path $ProjectRoot 'packaging\Chay_SPMS.bat') -Destination $OutDir -Force
Copy-Item -Path (Join-Path $ProjectRoot 'packaging\Reset_Du_Lieu_Mau.bat') -Destination $OutDir -Force
Copy-Item -Path (Join-Path $ProjectRoot 'packaging\HUONG_DAN.txt') -Destination $OutDir -Force

Write-Host "[6/6] Dang thu thap static files, kiem tra he thong va nen ZIP..."
$PortablePython = Join-Path $PythonDir 'python.exe'
$PortableManage = Join-Path $AppDir 'manage.py'

& $PortablePython -s $PortableManage collectstatic --noinput
if ($LASTEXITCODE -ne 0) {
    throw "collectstatic that bai (exit code $LASTEXITCODE)."
}

& $PortablePython -s $PortableManage check
if ($LASTEXITCODE -ne 0) {
    throw "Django system check that bai (exit code $LASTEXITCODE)."
}

Get-ChildItem -Path $AppDir -Recurse -Directory -Filter '__pycache__' | Remove-Item -Recurse -Force

Compress-Archive -Path $OutDir -DestinationPath $ZipPath -CompressionLevel Optimal -Force

$ZipSizeMB = [math]::Round((Get-Item $ZipPath).Length / 1MB, 2)
Write-Host ""
Write-Host "================================================================"
Write-Host "  DONG GOI PORTABLE THANH CONG!"
Write-Host "================================================================"
Write-Host "  Thu muc portable : $OutDir"
Write-Host "  File nen ZIP     : $ZipPath ($ZipSizeMB MB)"
Write-Host "================================================================"
