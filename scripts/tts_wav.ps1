# Liest einen Text mit der Windows-Sprachausgabe (lokal) in eine WAV-Datei
# (16 kHz, mono, 16 Bit) und protokolliert je Wort Zeitpunkt und Zeichenstelle.
param(
    [Parameter(Mandatory)] [string] $TextFile,
    [Parameter(Mandatory)] [string] $WavFile,
    [Parameter(Mandatory)] [string] $TimingFile,
    [string] $Voice = 'Microsoft Hedda Desktop',
    [int] $Rate = 0
)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech

$source = @'
using System;
using System.Collections.Generic;
using System.Globalization;
using System.Speech.Synthesis;
using System.Speech.AudioFormat;
using System.Text;

public static class PrompterTts {
    public static string Speak(string text, string wav, string voice, int rate) {
        var rows = new List<string>();
        using (var synth = new SpeechSynthesizer()) {
            synth.SelectVoice(voice);
            synth.Rate = rate;
            var format = new SpeechAudioFormatInfo(16000, AudioBitsPerSample.Sixteen, AudioChannel.Mono);
            synth.SetOutputToWaveFile(wav, format);
            synth.SpeakProgress += (s, e) => rows.Add(
                "[" + e.AudioPosition.TotalSeconds.ToString("0.000", CultureInfo.InvariantCulture)
                + "," + e.CharacterPosition + "," + e.CharacterCount + "]");
            synth.Speak(text);
        }
        return "[" + string.Join(",", rows) + "]";
    }
}
'@
$assembly = [System.Speech.Synthesis.SpeechSynthesizer].Assembly.Location
if ($PSVersionTable.PSEdition -eq 'Core') {
    throw 'Bitte mit Windows PowerShell (powershell.exe) ausführen.'
}
Add-Type -TypeDefinition $source -ReferencedAssemblies $assembly

$text = [IO.File]::ReadAllText((Resolve-Path $TextFile), [Text.Encoding]::UTF8)
$json = [PrompterTts]::Speak($text, [IO.Path]::GetFullPath($WavFile), $Voice, $Rate)
[IO.File]::WriteAllText([IO.Path]::GetFullPath($TimingFile), $json)
