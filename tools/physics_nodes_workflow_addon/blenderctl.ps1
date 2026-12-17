# SPDX-License-Identifier: GPL-3.0-or-later
# Use only the selected Blender distribution's Python interpreter.
$ErrorActionPreference = 'Stop'
try {
    $index = [Array]::IndexOf($args, '--blender')
    if ($index -lt 0 -or $index + 1 -ge $args.Count) {
        throw 'Supply --blender followed by the absolute path to blender.exe.'
    }
    $hostPath = [string]$args[$index + 1]
    if ($hostPath -notmatch '^[a-zA-Z]:[\\/]' -or [IO.Path]::GetFileName($hostPath) -ine 'blender.exe' -or
        -not (Test-Path -LiteralPath $hostPath -PathType Leaf)) {
        throw 'Select a local Blender 5.3.0 installation with an absolute path to blender.exe.'
    }
    $python = Join-Path ([IO.Path]::GetDirectoryName($hostPath)) '5.3\python\bin\python.exe'
    if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
        throw 'The selected Blender distribution is missing 5.3/python/bin/python.exe.'
    }
    $entry = Join-Path $PSScriptRoot '_native_cli\cli.py'
    & $python -I -B -X utf8 $entry @args
    exit $LASTEXITCODE
} catch {
    @{ command = 'run'; ok = $false; error = @{ code = 'INVALID_REQUEST'; message = $_.Exception.Message } } |
        ConvertTo-Json -Compress
    exit 2
}
