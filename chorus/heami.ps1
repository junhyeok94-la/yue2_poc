param([string]$Folder)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $s.SelectVoice('Microsoft Heami Desktop')
    $s.Rate = -4
    $i = 0
    foreach ($line in (Get-Content -Encoding UTF8 -LiteralPath (Join-Path $Folder 'codes.txt'))) {
        $s.SetOutputToWaveFile((Join-Path $Folder "$i.wav"))
        $s.Speak($line)
        $i++
        $s.SetOutputToNull()
    }
} finally { $s.Dispose() }

