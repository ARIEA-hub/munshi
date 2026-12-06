# Narration: one WAV per segment, using a Windows neural/OneCore voice (default: Microsoft Heera, English (India)).
#   powershell -ExecutionPolicy Bypass -File tools/video/tts.ps1 -Script segments.json -OutDir out/audio [-Voice "Heera"] [-Rate 1.0] [-Pitch 1.0]
param([string]$Script, [string]$OutDir, [string]$Voice = "Heera", [double]$Rate = 1.0, [double]$Pitch = 1.0)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Media.SpeechSynthesis.SpeechSynthesizer, Windows.Media.SpeechSynthesis, ContentType = WindowsRuntime]
$null = [Windows.Storage.Streams.DataReader, Windows.Storage.Streams, ContentType = WindowsRuntime]
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Await($op, [Type]$t) { $task = $asTask.MakeGenericMethod($t).Invoke($null, @($op)); $task.Wait(-1) | Out-Null; $task.Result }

$synth = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer
$v = [Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices | Where-Object { $_.DisplayName -like "*$Voice*" } | Select-Object -First 1
if ($v) { $synth.Voice = $v } else { Write-Warning "Voice '$Voice' not found; using default" }
$synth.Options.SpeakingRate = $Rate
$synth.Options.AudioPitch = $Pitch   # 1.0 = natural; higher sounds younger and brighter
New-Item -ItemType Directory -Force $OutDir | Out-Null
$segments = Get-Content $Script -Raw -Encoding UTF8 | ConvertFrom-Json
foreach ($s in $segments) {
    # A segment may carry SSML ("ssml") for expressive delivery: pitch, pace, emphasis and pauses per phrase.
    if ($s.ssml) { $op = $synth.SynthesizeSsmlToStreamAsync($s.ssml) } else { $op = $synth.SynthesizeTextToStreamAsync($s.say) }
    $stream = Await $op ([Windows.Media.SpeechSynthesis.SpeechSynthesisStream])
    $reader = New-Object Windows.Storage.Streams.DataReader($stream.GetInputStreamAt(0))
    $n = [uint32]$stream.Size
    Await ($reader.LoadAsync($n)) ([uint32]) | Out-Null
    $bytes = New-Object byte[] $n
    $reader.ReadBytes($bytes)
    [IO.File]::WriteAllBytes((Join-Path $OutDir "$($s.id).wav"), $bytes)
    Write-Output "$($s.id) $n bytes"
}
