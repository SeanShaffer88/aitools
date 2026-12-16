$ErrorActionPreference = 'Stop'
$project = 'toolbox-mock-' + [guid]::NewGuid().ToString('N')
$file = Join-Path $PSScriptRoot 'compose.yaml'
$prefix = @('compose', '-f', $file, '-p', $project)
try {
    & docker @prefix config --quiet
    if ($LASTEXITCODE) { throw 'Compose config check failed.' }
    & docker @prefix up --no-build --pull never --wait --wait-timeout 30
    if ($LASTEXITCODE) { throw 'The mock did not start. Check the Docker engine and the pinned image.' }
    $address = & docker @prefix port mock 8080
    if ($LASTEXITCODE -or $address -notmatch '^127\.0\.0\.1:[1-9][0-9]{0,4}$') {
        throw 'The mock did not report a loopback address.'
    }
    & py -3 -I (Join-Path $PSScriptRoot 'verify.py') "http://$address"
    if ($LASTEXITCODE) { throw 'The HTTP response check failed.' }
}
finally {
    & docker @prefix down --timeout 5
    if ($LASTEXITCODE) { throw "Cleanup failed for the test project: $project" }
}
