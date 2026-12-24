param([string]$Output = "build\Yapper-Setup.exe", [switch]$IncludePersonalFonts)

$ErrorActionPreference = 'Stop'
$project = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $project
$stage = Join-Path $project ("build\preview-" + [guid]::NewGuid().ToString('N'))
$payload = Join-Path $stage 'payload'
$app = Join-Path $payload 'resources\app'
$archive = Join-Path $stage 'python.tar.gz'
$zip = Join-Path $stage 'payload.zip'
$stub = Join-Path $stage 'installer-stub.exe'
$release = 'https://github.com/astral-sh/python-build-standalone/releases/download/20261215/cpython-3.12.16%2B20261215-x86_64-pc-windows-msvc-install_only.tar.gz'
$expectedSha256 = 'B5BD28026FACBCA690B9BD546D98E638A1FA9351298DE0896F0D31073C4E7A81'

New-Item -ItemType Directory -Path $app -Force | Out-Null
Copy-Item 'electron\node_modules\electron\dist\*' $payload -Recurse -Force
Move-Item (Join-Path $payload 'electron.exe') (Join-Path $payload 'Yapper.exe')
Add-Type -Path (Join-Path $project 'packaging\SetExecutableIcon.cs')
[SetExecutableIcon]::Apply((Join-Path $payload 'Yapper.exe'), (Join-Path $project 'assets\yapper-custom-icon.ico'))
New-Item -ItemType Directory -Path (Join-Path $app 'electron'), (Join-Path $app 'yapper'), (Join-Path $app 'assets') -Force | Out-Null
New-Item -ItemType Directory -Path (Join-Path $app 'models') -Force | Out-Null
Copy-Item 'models\silero_vad_v6.onnx' (Join-Path $app 'models')
Copy-Item 'electron\*.js', 'electron\*.html', 'electron\*.css' (Join-Path $app 'electron')
Copy-Item 'electron\icons' (Join-Path $app 'electron') -Recurse
Copy-Item 'yapper\*.py' (Join-Path $app 'yapper')
Copy-Item 'run.py', 'requirements.txt', 'requirements-gpu.txt' $app
Copy-Item 'assets\yapper-custom-icon.ico', 'assets\yapper_logo_transparent.png' (Join-Path $app 'assets')
Copy-Item 'assets\benchmark-voice.flac' (Join-Path $app 'assets')
Copy-Item 'assets\sound_effects' (Join-Path $app 'assets') -Recurse
$csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
& $csc /nologo /target:winexe "/out:$(Join-Path $payload 'Uninstall Yapper.exe')" '/win32icon:assets\yapper-custom-icon.ico' /reference:System.Windows.Forms.dll /reference:System.Drawing.dll 'packaging\Uninstaller.cs'
if ($LASTEXITCODE -ne 0) { throw 'Failed to compile uninstaller.' }
if ($IncludePersonalFonts) {
    Copy-Item 'assets\main_font.otf', 'assets\Bethany_Elingston.otf' (Join-Path $app 'assets')
}
[IO.File]::WriteAllText((Join-Path $app 'package.json'), '{"name":"yapper","version":"2.1.0","main":"electron/main.js"}')

$mainPath = Join-Path $app 'electron\main.js'
$main = [IO.File]::ReadAllText($mainPath)
$main = "process.env.YAPPER_DATA_DIR = require('node:path').resolve(__dirname, '..', '..', '..', 'data');`r`nconst legacyData = require('node:path').resolve(process.env.YAPPER_DATA_DIR, '..', '..', 'Yapper Preview', 'data'); if (!require('node:fs').existsSync(process.env.YAPPER_DATA_DIR) && require('node:fs').existsSync(legacyData)) process.env.YAPPER_DATA_DIR = legacyData; process.env.YAPPER_ELECTRON_USER_DATA = require('node:path').join(process.env.YAPPER_DATA_DIR, 'electron');`r`n" + $main
$main = $main.Replace("path.join(app.getPath('home'), '.yapper', 'config.json')", "path.join(process.env.YAPPER_DATA_DIR, 'config.json')")
[IO.File]::WriteAllText($mainPath, $main)

$configPath = Join-Path $app 'yapper\config.py'
$config = [IO.File]::ReadAllText($configPath)
$config = $config.Replace('CONFIG_PATH = Path.home() / ".yapper" / "config.json"', 'CONFIG_PATH = Path(os.environ.get("YAPPER_DATA_DIR", str(Path.home() / ".yapper"))) / "config.json"')
[IO.File]::WriteAllText($configPath, $config)

Write-Host 'Downloading official Python 3.12 runtime...'
$cachedArchive = Join-Path $project 'build\installer-stage\python-build-standalone.tar.gz'
if (Test-Path $cachedArchive) { Copy-Item $cachedArchive $archive } else { Invoke-WebRequest -Uri $release -OutFile $archive }
if ((Get-FileHash $archive -Algorithm SHA256).Hash -ne $expectedSha256) { throw 'Python archive SHA-256 mismatch.' }
tar -xzf $archive -C $app
if ($LASTEXITCODE -ne 0) { throw 'Failed to extract Python runtime.' }

Write-Host 'Compressing installer payload...'
Add-Type -AssemblyName System.IO.Compression.FileSystem
[IO.Compression.ZipFile]::CreateFromDirectory($payload, $zip, [IO.Compression.CompressionLevel]::Fastest, $false)
& $csc /nologo /target:winexe "/out:$stub" '/win32icon:assets\yapper-custom-icon.ico' /reference:System.Windows.Forms.dll /reference:System.Drawing.dll /reference:System.IO.Compression.dll /reference:System.IO.Compression.FileSystem.dll /reference:Microsoft.CSharp.dll 'packaging\PreviewInstaller.cs'
if ($LASTEXITCODE -ne 0) { throw 'Failed to compile installer stub.' }

$destination = [IO.Path]::GetFullPath((Join-Path $project $Output))
New-Item -ItemType Directory -Path (Split-Path $destination) -Force | Out-Null
$result = [IO.File]::Open($destination, [IO.FileMode]::Create, [IO.FileAccess]::Write)
try {
    $source = [IO.File]::OpenRead($stub)
    try { $source.CopyTo($result) } finally { $source.Dispose() }
    $source = [IO.File]::OpenRead($zip)
    try {
        $size = [long]$source.Length
        $source.CopyTo($result)
        $footer = [BitConverter]::GetBytes($size)
        $result.Write($footer, 0, $footer.Length)
    } finally { $source.Dispose() }
} finally { $result.Dispose() }

Write-Host "Built $destination"
