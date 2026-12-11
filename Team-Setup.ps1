#requires -Version 5.1
[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$repository = 'Mikey-18/ADE-Gruppe-4'
$releaseTag = 'kv8-wsl2-pilot-2026-12-11'
$packageDir = Join-Path $PSScriptRoot 'image\pakete'
$dataDir = Join-Path (Split-Path -Parent $PSScriptRoot) 'Daten'
$reference = Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $PSScriptRoot 'Ergebnisse\20261211t084127444229z-funktion\software.json') | ConvertFrom-Json
$archives = Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $PSScriptRoot 'Eingaben\archivtage.json') | ConvertFrom-Json

function Get-CheckedFile {
    param([string]$Destination, [string]$ExpectedHash, [string]$Url)
    $name = [IO.Path]::GetFileName($Destination)
    if (Test-Path -LiteralPath $Destination -PathType Leaf) {
        if ((Get-FileHash -LiteralPath $Destination -Algorithm SHA256).Hash -ne $ExpectedHash) {
            throw "Die vorhandene Datei weicht vom Referenzlauf ab: $Destination"
        }
        Write-Host "Geprueft: $name"
        return
    }

    $temporary = "$Destination.download-$([Guid]::NewGuid().ToString('N'))"
    try {
        Write-Host "Lade $name"
        if ($Url) {
            & curl.exe --fail --location --retry 3 --connect-timeout 20 --silent --show-error --output $temporary $Url
        } else {
            & gh release download $releaseTag --repo $repository --pattern $name --output $temporary
        }
        if ($LASTEXITCODE -ne 0) { throw "Download fehlgeschlagen: $name" }
        if ((Get-FileHash -LiteralPath $temporary -Algorithm SHA256).Hash -ne $ExpectedHash) {
            throw "SHA-256 des Downloads weicht vom Referenzlauf ab: $name"
        }
        [IO.File]::Move($temporary, $Destination)
    } finally {
        if (Test-Path -LiteralPath $temporary -PathType Leaf) {
            Remove-Item -LiteralPath $temporary -ErrorAction Stop
        }
    }
}

[IO.Directory]::CreateDirectory($packageDir) | Out-Null
[IO.Directory]::CreateDirectory($dataDir) | Out-Null
Get-CheckedFile (Join-Path $packageDir 'python-runtime.tar') $reference.sha256.'python-runtime.tar' ''
Get-CheckedFile (Join-Path $packageDir 'ubuntu-root.tar.xz') $reference.sha256.'ubuntu-root.tar.xz' $reference.ubuntu_url
Get-CheckedFile (Join-Path $packageDir 'java.tgz') $reference.sha256.'java.tgz' 'https://github.com/adoptium/temurin17-binaries/releases/download/jdk-17.0.21.1%2B2/OpenJDK17U-jdk_x64_linux_hotspot_17.0.21.1_2.tar.gz'
Get-CheckedFile (Join-Path $packageDir 'cassandra.tgz') $reference.sha256.'cassandra.tgz' 'https://archive.apache.org/dist/cassandra/5.0.9/apache-cassandra-5.0.9-bin.tar.gz'
foreach ($archive in $archives) {
    Get-CheckedFile (Join-Path $dataDir $archive.filename) $archive.sha256_xz $archive.url
}
Write-Host 'Alle Pakete und die drei KV8-Archive sind bereit.'
