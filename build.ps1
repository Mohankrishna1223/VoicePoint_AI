$ErrorActionPreference="Stop"
Set-Location -LiteralPath $PSScriptRoot
$framework="$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319"
$refs=@("/reference:$framework\WPF\System.Speech.dll","/reference:$framework\WPF\UIAutomationClient.dll","/reference:$framework\WPF\UIAutomationTypes.dll","/reference:$framework\WPF\WindowsBase.dll","/reference:System.Windows.Forms.dll","/reference:System.Drawing.dll")
$flags=@("/nologo","/platform:x64","/optimize+","/codepage:65001","Meo.cs","Commands.cs","Chrome.cs")
& "$framework\csc.exe" @refs /target:winexe /out:Meo.exe @flags
if ($LASTEXITCODE) {throw "Meo build failed"}
if (Test-Path MeoTests.cs) {
    & "$framework\csc.exe" @refs /target:exe /out:MeoTests.exe /main:Meo.Tests @flags MeoTests.cs
    if ($LASTEXITCODE) {throw "Test build failed"}
}

