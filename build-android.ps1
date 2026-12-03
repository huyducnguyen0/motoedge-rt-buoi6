param(
    [string]$SdkRoot = (Join-Path $PSScriptRoot '.tools\android-sdk'),
    [string]$JavaHome = $env:JAVA_HOME
)

$ErrorActionPreference = 'Stop'
if (-not $JavaHome) {
    $jdk = Get-ChildItem -Path "$env:USERPROFILE\.gradle\jdks\*\bin\javac.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($jdk) { $JavaHome = Split-Path (Split-Path $jdk.FullName -Parent) -Parent }
}
if (-not $JavaHome -or -not (Test-Path -LiteralPath (Join-Path $JavaHome 'bin\javac.exe'))) {
    throw 'Set JAVA_HOME to an installed JDK 17 or 21, or pass -JavaHome.'
}
if (-not (Test-Path -LiteralPath (Join-Path $SdkRoot 'platforms\android-36\android.jar'))) {
    throw 'Install Android SDK platform 36 and build tools 36.0.0, then pass -SdkRoot.'
}

$model = Join-Path $PSScriptRoot 'models\yolo26n.onnx'
if (-not (Test-Path -LiteralPath $model)) {
    $model = Join-Path (Split-Path $PSScriptRoot -Parent) 'yolo26n.onnx'
}
$sample = Join-Path $PSScriptRoot 'data\hanoi.mp4'
if (-not (Test-Path -LiteralPath $model)) { throw 'Run download_artifacts.py or place yolo26n.onnx in models.' }
if (-not (Test-Path -LiteralPath $sample)) { throw 'Run .venv\Scripts\python.exe prepare_sample.py first.' }
$assets = Join-Path $PSScriptRoot 'android\app\src\main\assets'
New-Item -ItemType Directory -Path $assets -Force | Out-Null
Copy-Item -LiteralPath $model -Destination (Join-Path $assets 'yolo26n.onnx') -Force
Copy-Item -LiteralPath $sample -Destination (Join-Path $assets 'hanoi.mp4') -Force
$resolvedSdk = (Resolve-Path -LiteralPath $SdkRoot).Path.Replace('\','/').Replace(':','\:')
[IO.File]::WriteAllText((Join-Path $PSScriptRoot 'android\local.properties'), "sdk.dir=$resolvedSdk`n")

$previousJavaHome = $env:JAVA_HOME
try {
    $env:JAVA_HOME = $JavaHome
    Push-Location (Join-Path $PSScriptRoot 'android')
    try {
        & '.\gradlew.bat' --no-daemon :app:assembleDebug :app:lintDebug
        if ($LASTEXITCODE -ne 0) { throw 'Android build or lint failed.' }
    } finally {
        Pop-Location
    }
} finally {
    $env:JAVA_HOME = $previousJavaHome
}
Write-Output (Join-Path $PSScriptRoot 'android\app\build\outputs\apk\debug\app-debug.apk')
