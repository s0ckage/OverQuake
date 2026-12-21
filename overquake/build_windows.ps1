# SPDX-License-Identifier: GPL-2.0-or-later
param(
    [Parameter(Mandatory)] [string] $Python,
    [Parameter(Mandatory)] [string] $MSBuild,
    [string] $Commit = "HEAD",
    [int] $Jobs = 4
)

$ErrorActionPreference = 'Stop'
function Invoke-Checked {
    param([string] $Program, [string[]] $Arguments)
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Program exited with $LASTEXITCODE" }
}

$source = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$project = Split-Path $source
$builds = Join-Path $project 'build'
$null = New-Item -ItemType Directory -Force $builds
if ((Get-Item $builds).PSDrive.Free -lt 30GB) { throw 'At least 30 GiB free space is required.' }
$id = (& git -C $source rev-parse --verify "$Commit^{commit}").Trim()
if ($LASTEXITCODE -or $id -notmatch '^[a-f0-9]{40}$') { throw 'Could not resolve the requested commit.' }

$work = Join-Path $builds ("windows-clean-" + [Guid]::NewGuid().ToString('N').Substring(0, 8))
$checkout = Join-Path $work 'source'
$tools = Join-Path $work 'tools'
$null = New-Item -ItemType Directory -Path $work,$tools
$pythonPath = (Resolve-Path -LiteralPath $Python).Path
$msbuildPath = (Resolve-Path -LiteralPath $MSBuild).Path
"@echo off`r`n`"$pythonPath`" -B %*" | Set-Content -Encoding ascii -LiteralPath (Join-Path $tools 'py.cmd')
$oldPath = $env:Path
$oldLink = $env:_LINK_
try {
    $env:Path = "$tools;$oldPath"
    # Retain local debugging symbols without embedding the workstation path.
    $env:_LINK_ = $oldLink + ' /PDBALTPATH:%_PDB%'
    Invoke-Checked git @('clone', '--shared', '--no-checkout', $source, $checkout)
    Invoke-Checked git @('-C', $checkout, 'checkout', '--detach', $id)
    Invoke-Checked git @('-C', $checkout, 'submodule', 'update', '--init', 'code/SDL3',
        'code/curl', 'code/libogg', 'code/libvorbis', 'code/opus', 'code/opusfile')
    Push-Location $checkout
    try {
        $options = @('/p:Configuration=Release', '/p:Platform=x64', '/p:PlatformToolset=v143', "/m:$Jobs", '/nr:false')
        Invoke-Checked $msbuildPath (@('code/SDL3/VisualC/SDL/SDL.vcxproj',
            "/p:IntDir=$work/sdl-obj/", "/p:OutDir=$work/sdl-out/") + $options)
        Invoke-Checked $msbuildPath (@('misc/msvc/quakezero.sln') + $options)
    } finally {
        Pop-Location
    }
    $artifacts = Join-Path $checkout 'build/Release/x64'
    $files = @('quakezero.x86_64.exe', 'SDL3.dll', 'opengl1x86_64.dll', 'opengl2x86_64.dll',
        'vulkanx86_64.dll', 'baseqz/qzbin.pk3', 'baseqz/pak01.pk3')
    $files | ForEach-Object {
        $hash = (Get-FileHash -LiteralPath (Join-Path $artifacts $_)).Hash.ToLowerInvariant()
        "$hash  $_"
    } | Set-Content -Encoding ascii (Join-Path $artifacts 'SHA256SUMS.txt')
    Write-Output $artifacts
} finally {
    $env:_LINK_ = $oldLink
    $env:Path = $oldPath
    Get-PSDrive ((Get-Item $work).PSDrive.Name) | Select-Object Name,Free
}
