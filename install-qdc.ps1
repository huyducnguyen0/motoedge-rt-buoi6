param(
    [string]$Serial,
    [string]$AdbPath = (Join-Path $PSScriptRoot '.tools\android-sdk\platform-tools\adb.exe'),
    [int]$AdbPort = 5037,
    [ValidateSet('every','periodic','adaptive')]
    [string]$Mode = 'every',
    [switch]$AutoPlay
)

$ErrorActionPreference = 'Stop'
if (-not (Test-Path -LiteralPath $AdbPath)) { throw 'Pass -AdbPath pointing to adb.exe.' }
$adbArgs = @('-P', "$AdbPort")
if ($Serial) { $adbArgs += @('-s', $Serial) }
& $AdbPath @adbArgs get-state
if ($LASTEXITCODE -ne 0) { throw 'No unique online Android device. Connect the QDC SSH tunnel, then select -Serial if needed.' }
$apk = Join-Path $PSScriptRoot 'android\app\build\outputs\apk\debug\app-debug.apk'
if (-not (Test-Path -LiteralPath $apk)) { throw 'Build the APK with build-android.ps1 first.' }
& $AdbPath @adbArgs install -r $apk
if ($LASTEXITCODE -ne 0) { throw 'APK installation failed.' }
$launchArgs = @('shell','am','start','-n','vn.motoedge.rt/.MainActivity','--es','mode',$Mode)
if ($AutoPlay) { $launchArgs += @('--ez','autoplay','true') }
& $AdbPath @adbArgs @launchArgs
if ($LASTEXITCODE -ne 0) { throw 'Application launch failed.' }
