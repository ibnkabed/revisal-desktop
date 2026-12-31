# Installs the Store package on a machine of the cloud build, signed for this trial alone, and checks the installed app.
#     pwsh tools/store_check.ps1 <package.msix> <out folder>
param([string]$Package, [string]$Out)
$ErrorActionPreference = 'Stop'
if (-not $env:CI) { throw 'This check installs a certificate and the app: it runs only on the cloud build.' }
New-Item -ItemType Directory -Force $Out | Out-Null
$publisher = (Get-Content store/identity.json -Raw | ConvertFrom-Json).publisher
$bin = Get-ChildItem 'C:\Program Files (x86)\Windows Kits\10\bin\10.*\x64\signtool.exe' | Sort-Object { [version]$_.Directory.Parent.Name } | Select-Object -Last 1
$trial = Join-Path $env:RUNNER_TEMP 'trial.msix'
Copy-Item $Package $trial
$cert = New-SelfSignedCertificate -Type Custom -Subject $publisher -KeyUsage DigitalSignature -CertStoreLocation Cert:\CurrentUser\My -TextExtension '2.5.29.37={text}1.3.6.1.5.5.7.3.3', '2.5.29.19={text}'
$file = Join-Path $env:RUNNER_TEMP 'trial.cer'
Export-Certificate -Cert $cert -FilePath $file | Out-Null
Import-Certificate -FilePath $file -CertStoreLocation Cert:\LocalMachine\TrustedPeople | Out-Null
& $bin.FullName sign /fd SHA256 /sha1 $cert.Thumbprint $trial
if ($LASTEXITCODE) { throw 'signing failed' }
Import-Module Appx -UseWindowsPowerShell -WarningAction SilentlyContinue
Add-AppxPackage $trial
$name = (Get-Content store/identity.json -Raw | ConvertFrom-Json).name
$app = Get-AppxPackage $name
"installed $($app.PackageFullName)"
$family = $app.PackageFamilyName
$data = "$env:LOCALAPPDATA\Packages\$family\LocalCache\Local\Revisal Desktop"

# The app checks itself inside its package: the banks, a book, a provider, the keys and the start with Windows.
powershell -NoProfile -Command "Invoke-CommandInDesktopPackage -PackageFamilyName '$family' -AppId RevisalDesktop -Command '$($app.InstallLocation)\Revisal-Desktop.exe' -Args '--selftest --online'"
foreach ($i in 1..90) { if (Test-Path "$data\selftest.json") { break }; Start-Sleep 1 }
Start-Sleep 1
if (-not (Test-Path "$data\selftest.json")) {
    Get-ChildItem "$env:LOCALAPPDATA\Revisal Desktop", "$env:LOCALAPPDATA\Packages\$family" -Recurse -ErrorAction SilentlyContinue | Select-Object -First 40 FullName
    throw 'the installed app did not check itself'
}
Get-Content "$data\selftest.json" | Tee-Object "$Out\selftest.json"
if (-not (Get-Content "$data\selftest.json" -Raw | ConvertFrom-Json).ok) { throw 'the check inside the package failed' }

# The window, opened as the Start menu opens it.
python tools/flyout_check.py 'Revisal Desktop' $Out -- explorer.exe "shell:AppsFolder\$family!RevisalDesktop"
$window = $LASTEXITCODE
Copy-Item "$data\logs\*" $Out -ErrorAction SilentlyContinue
$running = Get-Process Revisal-Desktop -ErrorAction SilentlyContinue
"running from $($running.Path | Select-Object -First 1)"
$running | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep 2
Remove-AppxPackage $app.PackageFullName
if (Get-AppxPackage $name) { throw 'the app was not removed' }
if (Test-Path "$env:LOCALAPPDATA\Revisal Desktop") { throw 'the app left files outside its package' }
'removed, nothing left'
exit $window
