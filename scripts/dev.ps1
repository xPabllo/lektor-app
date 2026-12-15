$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
try {
    $python = '.\.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $python)) {
        if (Get-Command uv -ErrorAction SilentlyContinue) {
            # Use Python's own Windows launchers to avoid rewriting PE resources.
            uv python install --no-bin --no-registry 3.12
            if ($LASTEXITCODE -ne 0) { throw 'Nie udało się przygotować Pythona 3.12.' }
            $interpreter = uv python find --managed-python 3.12
            if ($LASTEXITCODE -ne 0) { throw 'Nie znaleziono Pythona 3.12.' }
            & $interpreter -m venv --without-pip .venv
        } elseif (Get-Command py -ErrorAction SilentlyContinue) {
            $installed = py -0 | Out-String
            $version = '3.12', '3.11', '3.13', '3.14' | Where-Object {
                $installed.Contains($_)
            } | Select-Object -First 1
            if (-not $version) { throw 'Zainstaluj Python 3.12 lub uv.' }
            py "-$version" -m venv .venv
        } elseif (Get-Command python -ErrorAction SilentlyContinue) {
            python -m venv .venv
        } else {
            throw 'Zainstaluj Python 3.12 lub uv.'
        }
        if ($LASTEXITCODE -ne 0) { throw 'Nie udało się utworzyć środowiska .venv.' }
    }
    & $python .\scripts\dev.py @args
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} finally {
    Pop-Location
}
