# AI Lektor

Lokalne studio do transkrypcji, tłumaczenia i nagrywania lektora. Działa bez kluczy API. Do pierwszej instalacji i pobrania modeli potrzebujesz internetu. Po pobraniu modeli zestaw **Whisper + NLLB + Piper** działa offline.

![Ekran wgrywania audio](docs/upload.png)

## Windows 10 i 11

1. Przygotuj 64-bitowy Windows, Python 3.11+ (zalecany 3.12), Node.js 20+ z npm i FFmpeg z ffprobe w PATH. Zarezerwuj kilka GB wolnego miejsca. Jeśli brakuje narzędzi, w PowerShell zainstaluj potrzebne składniki. Python może być dostarczony przez uv.

   ```powershell
   winget install --id astral-sh.uv -e
   winget install --id OpenJS.NodeJS.LTS -e
   winget install --id Gyan.FFmpeg -e
   ```

2. Otwórz nowy PowerShell w katalogu repozytorium `lektor-app`, gdzie znajduje się ten plik README. Sprawdź `node --version`, `npm.cmd --version`, `ffmpeg -version` i `uv --version`. Bez uv wystarczy dostępny w PATH Python lub launcher `py`.
3. Uruchom aplikację jedną komendą z katalogu repozytorium.

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\dev.ps1
   ```

4. Poczekaj na uruchomienie Uvicorna i Vite. Otwórz [AI Lektor](http://localhost:5173). W prawym górnym rogu sprawdź stan FFmpeg i CUDA. **Ctrl+C** w oknie terminala kończy oba procesy. Serwery korzystają z portów 8000 i 5173.
5. Przy pierwszym starcie skrypt tworzy `.venv`, instaluje pakiety Pythona i wykonuje `npm ci`. Kolejne uruchomienia sprawdzają zmiany w listach zależności. Nie trzeba aktywować środowiska. Przygotowany komputer może użyć flagi `--skip-install` po nazwie skryptu.

Jeśli masz kartę NVIDIA, Whisper próbuje użyć CUDA i float16. Brak bibliotek GPU powoduje ponowienie na CPU z int8. W Windows z uv przy brakującej bibliotece cuBLAS można wykonać poniższą komendę po instalacji projektu i ponownie uruchomić serwer.

```powershell
uv pip install --python .venv\Scripts\python.exe nvidia-cublas-cu12
```

## Linux i macOS

Zainstaluj te same narzędzia. FFmpeg jest dostępny m.in. przez `sudo apt install ffmpeg` na Ubuntu lub `brew install ffmpeg` w macOS. W katalogu projektu wykonaj `bash scripts/dev.sh`. Skrypt obsługuje uv i standardowy Python z modułem venv. Na macOS zalecany jest Apple Silicon. Na komputerach Mac z procesorem Intel przeszkodą jest brak odpowiednich pakietów PyTorch dla użytej wersji NLLB.

## Pierwsze nagranie

1. Kliknij **Użyj przykładu** lub przeciągnij własny MP3, WAV, M4A lub OGG do 200 MB. Plik [demo.mp3](samples/demo.mp3) zawiera około 21 sekund angielskiej mowy. Uruchom transkrypcję z automatycznym językiem i modelem Small.
2. Klikaj czasy, aby odsłuchać fragmenty. Popraw tekst i wybierz **Zapisz zmiany**. W drugim zdaniu próbki chodzi o łódź, czyli *boat*. Zachowaj adres z identyfikatorem po `#`, jeśli chcesz powrócić do projektu.
3. Przejdź do tłumaczenia. Wybierz **Polski**, dostawcę **NLLB** i kliknij **Tłumacz**. Przy pierwszym użyciu model `facebook/nllb-200-distilled-600M` pobiera ponad 2 GB danych. Popraw przekład w prawej kolumnie.
4. Przejdź do lektora. Wybierz **Piper** i głos **Gosia** lub **Darkman**. Odsłuchaj próbkę i wygeneruj ścieżkę. Alternatywnie użyj domyślnego Edge TTS z głosami Zofia i Marek. Maksymalne przyspieszenie domyślnie wynosi 1,35×.
5. Odsłuchaj MP3 i pobierz pliki. Pomarańczowe ostrzeżenia oznaczają zbyt długie zdania. Wróć do kroku **Lektor**, skróć przekład i kliknij **Regeneruj** przy poprawionym zdaniu. Gdy poprawiasz kilka zdań, możesz wygenerować całość ponownie.
6. Opcjonalnie otwórz **YouTube** i podaj link. Film jest wyłącznie osadzany. Aplikacja nie pobiera z niego ścieżki audio ani obrazu.

![Korekta transkrypcji i polskiego przekładu](docs/translation.png)

![Ustawienia lektora w motywie ciemnym](docs/voice.png)

## Funkcje dodatkowe

- **Miks MP3** powstaje razem z samym lektorem. Drugi plik, `mix.mp3`, zawiera oryginał ustawiony na 25% amplitudy i głos lektora.
- **Rozpoznaj mówców** w kroku Lektor pobiera przy pierwszej analizie model WeSpeaker (około 27 MB). Zaznacz **Przypisz głosy do mówców**, dobierz głosy i wygeneruj całość. Model grupuje wypowiedzi według podobieństwa głosu. Nie rozpoznaje tożsamości osób.
- **Skróć tłumaczenie** pojawia się po ustawieniu klucza OpenAI. Po kliknięciu bieżące tłumaczenie trafia do usługi OpenAI. Propozycję zobaczysz w tabeli, gdzie możesz ją poprawić przed zapisaniem. Potem ponownie wygeneruj zmienione zdanie.
- **XTTS-v2** wymaga dodatkowych zależności i własnego lokalnego katalogu z modelem. [Instrukcja XTTS](docs/XTTS.md) opisuje sposób konfiguracji. Używaj tylko nagrań, do których masz odpowiednie uprawnienia.

### Próbka z dwiema osobami

Wgraj [dialogue.mp3](samples/dialogue.mp3), ustaw język nagrania na polski i model Small. Wybierz również polski jako język docelowy i kliknij **Tłumacz**. Tekst zostanie skopiowany bez zmiany języka. W kroku **Lektor** wybierz Piper i uruchom rozpoznawanie mówców. Dla tej próbki oczekiwana kolejność to 1, 2, 1, 2. Rozpoznawanie przypisuje jeden głos do całego segmentu Whispera. Wypowiedzi jednoczesne, krótkie wtrącenia i hałas mogą powodować błędne przypisania.

## Konfiguracja i dane

Plik `.env` jest opcjonalny. Aby zmienić ustawienia, skopiuj `.env.example` do `.env` w katalogu głównym i zrestartuj aplikację. Nie publikuj pliku z kluczami.

| Zmienna | Zastosowanie |
|---|---|
| `WHISPER_MODEL` | `tiny`, `base`, `small` (domyślny), `medium` lub `large-v3` |
| `DEEPL_API_KEY` | Udostępnia DeepL i wybiera go jako domyślny |
| `OPENAI_API_KEY` | Udostępnia tłumaczenie z kontekstem sąsiednich zdań |
| `OPENAI_MODEL` | Domyślnie `gpt-4o-mini` |

Whisper i NLLB używają pamięci podręcznej Hugging Face. Piper odkłada pobrane głosy w `data/models/piper`. Oryginał, WAV, stan, teksty i nagrania pozostają lokalnie w `data/jobs/<job_id>/`. Zatrzymaj serwer przed usunięciem niepotrzebnego katalogu zadania. DeepL i OpenAI przesyłają tekst do wybranego dostawcy i mogą naliczać opłaty. Edge TTS przesyła tekst do Microsoftu. Osadzenie filmu łączy przeglądarkę z YouTube.

## Architektura

```mermaid
flowchart TD
    UI[React + Vite] -->|HTTP /api| API[FastAPI + Uvicorn]
    UI -->|status co sekundę| API
    API --> Q[Kolejka w jednym wątku]
    Q --> W[FFmpeg 16 kHz mono + faster-whisper]
    W --> FS[(data/jobs)]
    API <-->|korekta i eksport| FS
    Q --> TR[NLLB / DeepL / OpenAI]
    TR --> FS
    Q --> T[Edge TTS / Piper]
    T --> M[FFmpeg atempo + pydub + loudnorm]
    M --> FS
    API -->|manifest i audio| A[Web Audio]
    Y[YouTube IFrame Player API] -->|czas i stan| A
```

[Dokumentacja API](http://127.0.0.1:8000/docs) zawiera schematy żądań. [Decyzje projektowe](docs/DECISIONS.md) opisują algorytm dopasowania, zachowanie po edycji i powody wyboru narzędzi.

## Testy i kontrola jakości

[Raport z weryfikacji](docs/VERIFICATION.md) zawiera pomiary dla obu nagrań, wyniki testów i zakres sprawdzenia YouTube.

Polecenia dla PowerShell po pierwszym uruchomieniu, od katalogu repozytorium. Na Linux i macOS użyj `.venv/bin/python` i `npm`.

```powershell
.\.venv\Scripts\python.exe -m pytest backend -q
.\.venv\Scripts\python.exe -m ruff check backend scripts
.\.venv\Scripts\python.exe -m ruff format --check backend scripts
Push-Location frontend
npm.cmd test
npm.cmd run lint
npm.cmd run build
Pop-Location
```

Testy domyślne nie pobierają modeli. Testy integracyjne korzystają z prawdziwego Whispera, NLLB, WeSpeaker i obu polskich głosów Piper. Poniżej używamy modelu Small. Pominięcie zmiennej wybiera Tiny.

```powershell
$env:TEST_WHISPER_MODEL = "small"
.\.venv\Scripts\python.exe -m pytest backend -m integration -q
```

Aby sprawdzić napisy, w VLC otwórz oryginał lub wideo o tej samej osi czasu. Wybierz **Napisy → Dodaj plik z napisami** i wskaż kolejno `original.srt` oraz `translated.srt`. Oba pliki są zapisane w UTF-8 i zachowują czas oryginalnych wypowiedzi.

## Test ręczny synchronizacji YouTube

1. Użyj własnego filmu z możliwością osadzenia i identycznego nagrania audio. Wybierz kilka wyraźnych wypowiedzi rozdzielonych ciszą. Wgraj nagranie, popraw tekst, przetłumacz i wygeneruj lektora.
2. W kroku **YouTube** wklej adres, kliknij **Wczytaj film**, potem **Włącz lektora**. Poczekaj na załadowanie fragmentów. Zacznij z przesunięciem 0,0 s.
3. Uruchom film. Zatrzymaj go w środku wypowiedzi na kilka sekund. Lektor ma natychmiast zamilknąć. Po wznowieniu powinien kontynuować od środka zdania.
4. Przewiń podczas odtwarzania do środka późniejszego zdania, potem do wcześniejszego. W obu przypadkach stary głos powinien zniknąć, a pod filmem powinny pojawić się odpowiednie teksty. Powtórz po pauzie oraz przy buforowaniu.
5. Przy prędkości 1× porównaj czas startu ze znacznikiem `start` w `/api/jobs/{id}/manifest`. Przy wejściu w środek zdania uwzględnij pozycję wewnątrz bufora. Cel to różnica poniżej 150 ms. Test Vitest sprawdza ją na kontrolowanym zegarze. Do oceny rzeczywistego toru audio użyj własnego materiału z jednoczesnym sygnałem wizualnym i dźwiękowym.
6. Sprawdź głośność filmu 25% i lektora 100%. Włącz inteligentne ściszanie i posłuchaj, czy w przerwie film wraca do 80%. Zmień przesunięcie na +0,5 s, otwórz film ponownie i sprawdź, czy wartość się zachowała. Przycisk **Wyzeruj przesunięcie** przywraca 0,0 s.

Próbka `demo.mp3` jest niezależnym nagraniem. Może posłużyć do sprawdzenia zegara i sterowania z dowolnym filmem, ale sens zdań będzie zgodny z obrazem tylko dla odpowiadającego im materiału.

## Ograniczenia i rozwiązywanie problemów

- Aplikacja jest lokalna, dla jednego użytkownika. Nie udostępniaj portów publicznie. Używaj jednego procesu Uvicorna. Po przerwaniu serwera uruchom ponownie niedokończony krok.
- Jeśli nagłówek zgłasza brak FFmpeg, otwórz nowy terminal po instalacji i sprawdź PATH. Jeśli model nie został jeszcze pobrany, połącz się z internetem i powtórz krok. Dla języka japońskiego dostępna jest synteza Edge TTS.
- Długie nagrania wymagają pamięci na zdekodowane próbki, zwłaszcza w trybie YouTube. Limit rozmiaru dotyczy skompresowanego pliku. Opóźnienia Bluetooth, obciążenie komputera i ograniczenia osadzania filmu mogą wpływać na odtwarzanie.
- Rozpoznawanie i tłumaczenie mogą mylić słowa. Po poprawce oryginału sprawdź również przekład. Duże przepełnienie może skrócić końcówkę gotowej ścieżki. Podświetlanie słów jest przybliżone.
