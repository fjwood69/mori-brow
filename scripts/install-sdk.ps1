# Adds the Windows SDK version Chromium pins; the runner image has an older one.
$ErrorActionPreference = 'Stop'
$inc = "${env:ProgramFiles(x86)}\Windows Kits\10\Include\10.0.28000.0"
if (-not (Test-Path $inc)) {
  $exe = "$env:RUNNER_TEMP\winsdksetup.exe"
  Invoke-WebRequest 'https://download.microsoft.com/download/38ab8f6d-3676-4860-ae84-3361308b9d7f/KIT_BUNDLE_WINDOWSSDK_MEDIACREATION/winsdksetup.exe' -OutFile $exe
  $s = Get-AuthenticodeSignature $exe
  if ($s.Status -ne 'Valid' -or $s.SignerCertificate.Subject -notmatch 'O=Microsoft Corporation') { throw "bad signature: $($s.Status)" }
  $f = '/features OptionId.DesktopCPPx64 OptionId.DesktopCPPx86 OptionId.DesktopCPPArm64 OptionId.WindowsDesktopDebuggers OptionId.UWPCPP OptionId.SigningTools /q /norestart /ceip off'
  $p = Start-Process $exe -ArgumentList $f -PassThru -Wait
  if ($p.ExitCode -notin 0, 3010) { throw "SDK setup exit code $($p.ExitCode)" }
}
if (-not (Test-Path $inc)) { throw 'SDK 10.0.28000.0 is still missing' }
if (-not (Test-Path "${env:ProgramFiles(x86)}\Windows Kits\10\Debuggers\x64\dbghelp.dll")) { throw 'SDK debugging tools are missing' }
'SDK 10.0.28000.0 and debugging tools are ready'
