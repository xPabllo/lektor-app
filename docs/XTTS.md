# Opcjonalny lektor XTTS-v2

XTTS odtwarza barwę głosu z początku nagrania. Użyj własnego głosu albo nagrania osoby, która zgodziła się na takie wykorzystanie. Wybierz czystą wypowiedź jednej osoby. Aplikacja pomija początkową ciszę i pobiera do 10 sekund dźwięku. Po pominięciu ciszy muszą zostać co najmniej 3 sekundy.

## Instalacja na Windows

Najpierw uruchom zwykłą wersję według [README](../README.md), a potem zatrzymaj ją przez Ctrl+C. W PowerShell w katalogu `lektor-app` utwórz osobne środowisko. Poniższe wersje sprawdzono z Pythonem 3.12 i narzędziem `uv`. Podstawowe środowisko `.venv` pozostanie bez zmian.

```powershell
.\.venv\Scripts\python.exe -m venv --without-pip .cache\xtts-env
uv pip install --python .cache\xtts-env\Scripts\python.exe -r backend\requirements.txt "coqui-tts[ja]==0.28.0" "torch==2.8.0" "torchaudio==2.8.0" "transformers==4.57.6" "six==1.17.0"
```

Przeczytaj [warunki korzystania z modelu](https://huggingface.co/coqui/XTTS-v2/blob/main/LICENSE.txt). Jeśli je akceptujesz, pobierz z [oficjalnego repozytorium XTTS-v2](https://huggingface.co/coqui/XTTS-v2/tree/main) pliki `config.json`, `vocab.json` i `model.pth` do folderu `data/models/xtts-v2`. Korzystaj wyłącznie z zaufanych wag. Aplikacja sama nie pobiera modelu ani nie akceptuje jego licencji.

W pliku `.env` ustaw ścieżkę względem katalogu `lektor-app` albo podaj ścieżkę bezwzględną.

```dotenv
XTTS_MODEL_DIR=data/models/xtts-v2
```

Uruchamiaj wersję z XTTS poniższym poleceniem. Po zmianie zależności projektu ponów instalację pakietów przed startem.

```powershell
.\.cache\xtts-env\Scripts\python.exe scripts\dev.py --skip-install
```

Po przetłumaczeniu tekstu wybierz silnik XTTS i głos z nagrania. [XTTS-v2](https://coqui-tts.readthedocs.io/en/latest/models/xtts.html#languages) obsługuje wszystkie języki aplikacji poza ukraińskim. Model ładuje się przy pierwszym użyciu i pozostaje w pamięci. Synteza na CPU może trwać długo. Muzyka, szumy i zmiany mówcy w próbce pogarszają efekt.

## Weryfikacja

Testy podstawowe sprawdzają wybór modelu, przygotowanie próbki, odseparowanie cech głosu i zapis MP3. W osobnym środowisku sprawdzono też przepływ przez bibliotekę Coqui z małym modelem o losowych wagach. Taki test nie ocenia jakości klonowania. Po skonfigurowaniu oficjalnych wag można uruchomić test integracyjny z syntetycznym nagraniem z `samples/`.

```powershell
.\.cache\xtts-env\Scripts\python.exe -m pytest backend\tests\test_xtts.py -m integration -rs
```
