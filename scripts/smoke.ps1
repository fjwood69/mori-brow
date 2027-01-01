# Installs a finished build on a clean runner and checks that it is native and can render a page.
param([Parameter(Mandatory)][string]$Archive, [Parameter(Mandatory)][string]$Version, [Parameter(Mandatory)][string]$Cpu)
$ErrorActionPreference = 'Stop'
if (-not $env:ARCHIVE_KEY) { throw 'ARCHIVE_KEY is missing' }
$dir = Join-Path $env:RUNNER_TEMP 'smoke'
7z x -y "-o$dir" "-p$env:ARCHIVE_KEY" -bso0 -bsp0 $Archive
if ($LASTEXITCODE) { throw "7z failed: $LASTEXITCODE" }
$p = Start-Process "$dir/mini_installer.exe" -ArgumentList '--do-not-launch-chrome' -PassThru -Wait
if ($p.ExitCode) { throw "installer exit code $($p.ExitCode)" }
$exe = "$env:LOCALAPPDATA/Chromium/Application/chrome.exe"
$found = (Get-Item $exe).VersionInfo.ProductVersion
if ($found -ne $Version) { throw "expected $Version, installed $found" }
$b = [IO.File]::ReadAllBytes($exe)
$machine = [BitConverter]::ToUInt16($b, [BitConverter]::ToInt32($b, 0x3c) + 4)
$want = @{ x64 = 0x8664; arm64 = 0xAA64 }[$Cpu]
if ($machine -ne $want) { throw ('expected machine {0:x}, found {1:x}' -f $want, $machine) }
$page = 'data:text/html,<p id=r></p><script>r.textContent=6*7</script>'
$o = "$dir/dom.txt"
$c = Start-Process $exe -ArgumentList '--headless=new', "--user-data-dir=$dir/profile", '--dump-dom', "`"$page`"" -RedirectStandardOutput $o -PassThru
if (-not $c.WaitForExit(120000)) { $c.Kill($true); throw 'chrome did not exit within 2 minutes' }
if ((Get-Content $o -Raw) -notmatch '>42<') { throw 'page did not render' }
"PASS: $Version $Cpu installs, is native and renders a page with JavaScript"
