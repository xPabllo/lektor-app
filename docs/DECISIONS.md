# Decyzje projektowe

## 0. Uruchomienie

- Aplikacja ma własne repozytorium i środowisko w katalogu `lektor-app`. Zalecamy Pythona 3.12 ze względu na dostępność bibliotek audio. Skrypty używają uv lub standardowego venv.
- Frontend wywołuje względne adresy `/api`. Proxy Vite przekazuje ruch do Uvicorna na 127.0.0.1. Oba serwery działają lokalnie.
- Manrope jest instalowany z npm i serwowany lokalnie. Układ ma jeden aktywny krok, aby na małym ekranie pozostało miejsce na edycję i odsłuch.
