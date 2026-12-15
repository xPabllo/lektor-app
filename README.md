# AI Lektor

AI Lektor tworzy ścieżkę głosową i napisy bez kluczy API. W kroku **Źródło** wybierz **Plik audio**, aby pracować nad własnym nagraniem, lub **Link YouTube**, aby automatycznie przygotować polskiego lektora z publicznych napisów filmu.

Do instalacji i pierwszego pobrania modeli potrzebujesz internetu. Po pobraniu modeli zestaw **Whisper + NLLB + Matcha v2 lub Piper** obsługuje własne pliki offline. Import napisów i odtwarzanie filmu z YouTube wymagają połączenia z internetem.

![Źródło – Plik audio](docs/upload.png)

![Źródło – Link YouTube](docs/youtube.png)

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

4. Poczekaj na uruchomienie Uvicorna i Vite. Otwórz [AI Lektor](http://localhost:5173). Pod panelem sprawdź stan FFmpeg i CUDA. Jeśli GPU jest niedostępne, zobaczysz oznaczenie CPU. **Ctrl+C** w oknie terminala kończy oba procesy. Serwery korzystają z portów 8000 i 5173.
5. Przy pierwszym starcie skrypt tworzy `.venv`, instaluje pakiety Pythona i wykonuje `npm ci`. Kolejne uruchomienia sprawdzają zmiany w listach zależności. Nie trzeba aktywować środowiska. Przygotowany komputer może użyć flagi `--skip-install` po nazwie skryptu.

Jeśli masz kartę NVIDIA, Whisper próbuje użyć CUDA i float16. Brak bibliotek GPU powoduje ponowienie na CPU z int8. W Windows z uv przy brakującej bibliotece cuBLAS można wykonać poniższą komendę po instalacji projektu i ponownie uruchomić serwer.

```powershell
uv pip install --python .venv\Scripts\python.exe nvidia-cublas-cu12
```

## Linux i macOS

Zainstaluj te same narzędzia. FFmpeg jest dostępny m.in. przez `sudo apt install ffmpeg` na Ubuntu lub `brew install ffmpeg` w macOS. W katalogu projektu wykonaj `bash scripts/dev.sh`. Skrypt obsługuje uv i standardowy Python z modułem venv. Na macOS zalecany jest Apple Silicon. Na komputerach Mac z procesorem Intel przeszkodą jest brak odpowiednich pakietów PyTorch dla użytej wersji NLLB.

## Wygląd i odsłuch

- Kroki projektu znajdziesz na górnym pasku. Na węższych ekranach kliknij nazwę bieżącego kroku, aby rozwinąć listę.
- Przycisk ze słońcem lub księżycem otwiera **Wygląd i animacje**. Wybierz motyw systemowy, jasny lub ciemny. Możesz wyłączyć animację fali. Aplikacja zapamięta ustawienia w przeglądarce i uwzględni systemowe ograniczenie ruchu.
- Wybierz **Użyj przykładu**, a potem **Odtwórz nagranie**. Przeciągnij wskaźnik po osi czasu. Po zaznaczeniu suwaka strzałki przesuwają odtwarzanie o sekundę, a z klawiszem Shift o pięć sekund. Przyciski Home i End przenoszą na początek i koniec.
- Dla nagrań do 3 minut i 8 MiB przeglądarka próbuje narysować wykres dźwięku. Fala w nagłówku reaguje wtedy na poziom odtwarzanego sygnału. Przy dłuższych lub większych plikach oraz w razie braku dekodera odtwarzacz korzysta z podziałki czasu.

## Pierwsze nagranie

### Link YouTube

1. W kroku **Źródło** wybierz **Link YouTube**. Przed wklejeniem adresu możesz wybrać **Język oryginału** i posłuchać głosu przez **Próbkę**. Wklej adres filmu z publicznymi napisami. Możesz użyć adresu `youtube.com/watch?v=…`, `youtu.be/…`, `youtube.com/shorts/…` lub `youtube.com/embed/…`. Wklejenie poprawnego linku rozpoczyna pracę automatycznie. Jeśli wpisujesz adres ręcznie, kliknij **Generuj lektora**.
2. Aplikacja odczyta tekst i czasy napisów za pomocą biblioteki [youtube-transcript-api](https://github.com/jdepoix/youtube-transcript-api). NLLB przetłumaczy tekst na polski, a **Matcha v2** przeczyta go wybranym głosem. Domyślnie aplikacja używa męskiego głosu Matcha. Polskie napisy trafiają do lektora bez ponownego tłumaczenia. Przy pierwszym użyciu aplikacja pobiera modele. Możesz przerwać przygotowanie przyciskiem **Anuluj**.
3. Po wygenerowaniu ścieżki otworzy się odtwarzacz YouTube. Aplikacja spróbuje rozpocząć odtwarzanie. Jeśli przeglądarka je zablokuje, kliknij **Odtwórz z lektorem**. Steruj filmem w odtwarzaczu. Pauza, wznowienie i przewijanie sterują również głosem.
4. Aby poprawić tekst, wybierz krok **Transkrypcja** lub **Tłumaczenie** i zapisz zmiany. Po poprawieniu przekładu przejdź do kroku **Lektor**, kliknij **Regeneruj** przy zmienionym zdaniu lub wygeneruj całość ponownie. Możesz też wybrać inny język, dostawcę tłumaczenia lub głos.
5. Nad odtwarzaczem kliknij **Pobierz pliki**. W kroku **Pobierz** znajdziesz ścieżkę lektora `dub.mp3`, napisy `original.srt` i `translated.srt` oraz tekst `transcript.txt`.

**Synchronizacja.** Dla automatycznych napisów aplikacja korzysta z czasów poszczególnych słów, gdy podaje je YouTube. Rozdziela zdania w jednym wierszu i uwzględnia dłuższe przerwy po przecinkach. Gdy dostępne są tylko czasy wierszy, początek kolejnego zdania w wierszu jest przybliżony. Sposób synchronizacji widać pod odtwarzaczem. Jeśli głos stale wyprzedza film, kliknij **Później**. Gdy się spóźnia, kliknij **Wcześniej**. Każde kliknięcie zmienia przesunięcie o 0,1 s. To ustawienie dotyczy odtwarzania danego filmu w tej przeglądarce. Nie zmienia pliku MP3.

**Aby odświeżyć czasy w starszej wersji lub zmienić język**, pod odtwarzaczem lub w kroku **Transkrypcja** wybierz **Odśwież lub zmień język**. Ustaw język i głos, a następnie kliknij **Pobierz napisy i wygeneruj**. Powstanie oddzielna wersja z nowym tłumaczeniem. Dotychczasowe poprawki zostaną w poprzedniej wersji. Przycisk **Wygeneruj ponownie** pozostawia źródło bez zmian. W trybie automatycznym aplikacja sprawdza metadane domyślnej ścieżki audio. Gdy nie może rozstrzygnąć, który język jest oryginalny, może być potrzebny ręczny wybór.

Pod odtwarzaczem możesz rozwinąć pełny tekst z tłumaczeniem. Lektor czyta całą wypowiedź, również po zakończeniu filmu, jeśli wymaga tego długość polskiego nagrania. Kompletność transkrypcji zależy od publicznych napisów. Jeśli brakuje w nich wypowiedzi, możesz wczytać własne nagranie i rozpoznać mowę za pomocą Whispera.

Film jest odtwarzany przez oficjalny odtwarzacz YouTube. Aplikacja nie pobiera obrazu ani dźwięku z YouTube. Z tego powodu dla samego linku niedostępne są odsłuch oryginału po kliknięciu czasu, miks z oryginałem, rozpoznawanie mówców i XTTS. Jeśli potrzebujesz tych funkcji, wybierz **Plik audio** i użyj własnego nagrania.

### Plik audio

1. Wybierz **Plik audio**. Przeciągnij nagranie, wybierz je z dysku lub wklej skopiowany plik skrótem Ctrl+V, jeśli przeglądarka obsługuje wklejanie plików. Obsługiwane formaty to MP3, WAV, M4A i OGG do 200 MB. Przycisk **Użyj przykładu** wczyta [demo.mp3](samples/demo.mp3) z około 21 sekundami angielskiej mowy. Uruchom transkrypcję z automatycznym językiem i modelem Small.
2. Klikaj czasy, aby odsłuchać fragmenty. Popraw tekst i wybierz **Zapisz zmiany**. W drugim zdaniu próbki chodzi o łódź, czyli *boat*. Do projektu wrócisz przez **Historię** albo adres z identyfikatorem po `#`.
3. Przejdź do tłumaczenia. Wybierz **Polski**, dostawcę **NLLB** i kliknij **Tłumacz**. Przy pierwszym użyciu model `facebook/nllb-200-distilled-600M` pobiera ponad 2 GB danych. Popraw przekład w prawej kolumnie.
4. W kroku **Lektor** wybierz głos i odsłuchaj próbkę. Dla języka polskiego domyślny jest lokalny silnik **Matcha v2** z głosem męskim lub żeńskim. Dostępne są również **Piper** z głosami Gosia i Darkman oraz **Edge TTS** z głosami Zofia i Marek. Maksymalne przyspieszenie w nowych projektach wynosi domyślnie 1,15×. Ustaw 1,00×, aby wyłączyć przyspieszanie.
5. Odsłuchaj MP3 i pobierz pliki. Pomarańczowe ostrzeżenia wskazują wypowiedzi, które wykraczają poza czas napisów. Aplikacja przesuwa kolejne wypowiedzi, a kiedy pojawia się przerwa, wraca do synchronizacji. Przy dłuższym przekładzie MP3 może trwać dłużej niż oryginał.
6. Opcjonalnie otwórz **YouTube** i podaj link do tej samej wersji filmu, z której pochodzi nagranie. Ten krok odtwarza gotowego lektora z filmem. Nie wymaga publicznych napisów i nie uruchamia tłumaczenia od początku.

![Korekta transkrypcji i polskiego przekładu](docs/translation.png)

![Ustawienia lektora w motywie ciemnym](docs/voice.png)

## Historia i ponowne generowanie

Otwórz **Historię** w prawym górnym rogu. Na małym ekranie służy do tego ikona zegara ze strzałką. Na liście znajdziesz projekty z plików audio i linków YouTube, w tym niedokończone zadania. Kliknij projekt, aby do niego wrócić. Ołówek zmienia nazwę wybranej wersji. Strzałka pobierania zapisuje gotowy plik `dub.mp3`.

![Historia projektów z wyszukiwarką i filtrami](docs/history.png)

- **Wygeneruj ponownie** w kroku **Pobierz** i nad odtwarzaczem tworzy nową wersję z tym samym głosem i tekstem. Ponowna synteza korzysta z zapisanego tłumaczenia. Pomija pobieranie napisów, transkrypcję i tłumaczenie. Przy identycznych ustawieniach obie wersje mogą brzmieć tak samo.
- Aby porównać różne głosy, otwórz krok **Lektor**, wybierz inny głos lub tempo i kliknij **Wygeneruj ponownie**. Poprzedni plik zostanie w historii. Kliknij numer wersji obok tytułu, aby otworzyć projekt, z którego powstała.
- Jeśli poprawisz tekst w gotowym projekcie, **Zapisz zmiany** utworzy osobną wersję. Po zmianie przekładu możesz odtworzyć brakujące zdania przyciskiem **Regeneruj** przy każdym z nich lub wygenerować całą ścieżkę. Do czasu ukończenia wersji roboczej kolejne poprawki zapisują się w niej. Przy przełączaniu projektów aplikacja zapisuje zmiany tekstu automatycznie.

![Odsłuch i ponowne generowanie lektora](docs/regenerate.png)

## Funkcje dodatkowe

- **Miks MP3** powstaje przy pracy z własnym plikiem audio. Drugi plik, `mix.mp3`, zawiera oryginał ustawiony na 25% amplitudy i głos lektora.
- **Rozpoznaj mówców** w kroku Lektor pobiera przy pierwszej analizie model WeSpeaker (około 27 MB). Zaznacz **Przypisz głosy do mówców**, dobierz głosy i wygeneruj całość. Model grupuje wypowiedzi według podobieństwa głosu. Nie rozpoznaje tożsamości osób.
- **XTTS-v2** wymaga dodatkowych zależności i własnego lokalnego katalogu z modelem. [Instrukcja XTTS](docs/XTTS.md) opisuje sposób konfiguracji. Używaj tylko nagrań, do których masz odpowiednie uprawnienia.

### Próbka z dwiema osobami

Wgraj [dialogue.mp3](samples/dialogue.mp3), ustaw język nagrania na polski i model Small. Wybierz również polski jako język docelowy i kliknij **Tłumacz**. Tekst zostanie skopiowany bez zmiany języka. W kroku **Lektor** wybierz Piper i uruchom rozpoznawanie mówców. Dla tej próbki oczekiwana kolejność to 1, 2, 1, 2. Rozpoznawanie przypisuje jeden głos do całego segmentu Whispera. Wypowiedzi jednoczesne, krótkie wtrącenia i hałas mogą powodować błędne przypisania.

## Konfiguracja i dane

Plik `.env` jest opcjonalny. Aby zmienić ustawienia, skopiuj `.env.example` do `.env` w katalogu głównym i zrestartuj aplikację. Nie publikuj pliku z kluczami.

| Zmienna | Zastosowanie |
|---|---|
| `WHISPER_MODEL` | `tiny`, `base`, `small` (domyślny), `medium` lub `large-v3` |
| `DEEPL_API_KEY` | Udostępnia DeepL i wybiera go domyślnie dla wgranych plików. Automatyczny import z YouTube używa NLLB |
| `OPENAI_API_KEY` | Udostępnia tłumaczenie z kontekstem sąsiednich zdań |
| `OPENAI_MODEL` | Domyślnie `gpt-4o-mini` |

Whisper, NLLB i [Matcha-TTS-PL-Edge-v2](https://huggingface.co/machinekind/Matcha-TTS-PL-Edge-v2) używają pamięci podręcznej Hugging Face. Każdy głos Matcha pobiera przy pierwszym użyciu około 89 MB plików ONNX i konfiguracji. Aplikacja korzysta z modeli Machinekind z [licencją CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) oraz z kolejności symboli fonetycznych Matcha-TTS (Shivam Mehta i współautorzy) z polskimi rozszerzeniami Machinekind. [Informacje o autorach i źródłach danych](https://huggingface.co/machinekind/Matcha-TTS-PL-Edge-v2/blob/main/ATTRIBUTION.md) znajdują się w repozytorium modelu. Wagi są pobierane osobno. Piper odkłada pobrane głosy w `data/models/piper`. Stan, teksty i wygenerowane nagrania pozostają lokalnie w `data/jobs/<job_id>/`. Przy wgraniu pliku katalog zawiera też oryginał i znormalizowany WAV. Przy wklejeniu linku backend używa identyfikatora filmu do odczytu publicznych napisów, a przeglądarka łączy się z YouTube podczas odtwarzania. Zatrzymaj serwer przed usunięciem niepotrzebnego katalogu zadania.

Aplikacja automatycznie zakłada lokalną bazę SQLite w `data/history.sqlite3`. Baza przechowuje m.in. nazwy, daty, źródła, statusy i relacje między wersjami. Przy uruchomieniu aplikacja odczytuje także wcześniejsze projekty. Kopię zapasową zrób po zatrzymaniu serwera, zachowując razem plik bazy i katalog `data/jobs/`. Kolejne wersje zajmują miejsce na dysku. Pliki bazy i projekty są wykluczone z Git.

DeepL i OpenAI przesyłają tekst do wybranego dostawcy i mogą naliczać opłaty. Edge TTS przesyła tekst do Microsoftu. Automatyczna ścieżka z linku używa lokalnego tłumaczenia i syntezy.

## Architektura

```mermaid
flowchart TD
    UI[React + Vite] -->|HTTP /api| API[FastAPI + Uvicorn]
    UI -->|status co sekundę| API
    API <-->|historia i nazwy wersji| DB[(SQLite)]
    API --> Q[Kolejka w jednym wątku]
    Q -->|plik audio| W[FFmpeg 16 kHz mono + faster-whisper]
    W --> FS[(data/jobs)]
    Q -->|link YouTube| C[Publiczne napisy + znaczniki czasu]
    C --> FS
    C --> PL[NLLB na polski]
    PL --> D[Matcha v2 / Piper]
    D --> M
    API <-->|korekta i eksport| FS
    Q --> TR[NLLB / DeepL / OpenAI]
    TR --> FS
    Q --> T[Matcha v2 / Edge TTS / Piper / opcjonalnie XTTS]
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

Testy domyślne nie pobierają modeli. Testy integracyjne korzystają z prawdziwego Whispera, NLLB, WeSpeaker, obu głosów Matcha i obu polskich głosów Piper. Poniżej używamy modelu Small. Pominięcie zmiennej wybiera Tiny.

```powershell
$env:TEST_WHISPER_MODEL = "small"
.\.venv\Scripts\python.exe -m pytest backend -m integration -q
```

Aby sprawdzić napisy, w VLC otwórz oryginał lub wideo o tej samej osi czasu. Wybierz **Napisy → Dodaj plik z napisami** i wskaż kolejno `original.srt` oraz `translated.srt`. Oba pliki są zapisane w UTF-8 i zachowują czas oryginalnych wypowiedzi.

## Test ręczny synchronizacji YouTube

1. Wybierz własny film z możliwością osadzenia i kilkoma wyraźnymi wypowiedziami rozdzielonymi ciszą. Jeśli film ma publiczne napisy, wklej adres w **Źródło → Link YouTube**. Sprawdź, czy po przygotowaniu głosu aplikacja otwiera właściwy film. W razie potrzeby kliknij **Odtwórz z lektorem**.
2. Aby powtórzyć test z własnym plikiem audio, wgraj nagranie z tej samej wersji filmu, popraw tekst, przetłumacz i wygeneruj lektora. W kroku **YouTube** wklej adres, kliknij **Wczytaj film**, potem **Włącz lektora**. W obu wariantach poczekaj na załadowanie fragmentów i zacznij z przesunięciem 0,0 s.
3. Uruchom film. Zatrzymaj go w środku wypowiedzi na kilka sekund. Lektor ma natychmiast zamilknąć. Po wznowieniu powinien kontynuować od środka zdania.
4. Przewiń podczas odtwarzania do środka późniejszego zdania, potem do wcześniejszego. W obu przypadkach stary głos powinien zniknąć, a pod filmem powinny pojawić się odpowiednie teksty. Powtórz po pauzie oraz przy buforowaniu.
5. Przy prędkości 1× porównaj czas startu ze znacznikiem `start` w `/api/jobs/{id}/manifest`. Przy wejściu w środek zdania uwzględnij pozycję wewnątrz bufora. Cel to różnica poniżej 150 ms. Test Vitest sprawdza ją na kontrolowanym zegarze. Do oceny rzeczywistego toru audio użyj własnego materiału z jednoczesnym sygnałem wizualnym i dźwiękowym.
6. Sprawdź głośność filmu 25% i lektora 100%. Włącz inteligentne ściszanie i posłuchaj, czy w przerwie film wraca do 80%. Kliknij pięć razy **Wcześniej**, sprawdź wskazanie **0,5 s wcześniej**, otwórz film ponownie i sprawdź, czy wartość się zachowała. Przycisk **Wyzeruj przesunięcie** przywraca 0,0 s.

Próbka `demo.mp3` jest niezależnym nagraniem. Może posłużyć do sprawdzenia zegara i sterowania z dowolnym filmem, ale sens zdań będzie zgodny z obrazem tylko dla odpowiadającego im materiału.

## Ograniczenia i rozwiązywanie problemów

- **Brak napisów po wklejeniu linku.** Import działa dla publicznie dostępnych napisów ręcznych lub automatycznych w języku obsługiwanym przez tłumacza. Prywatne filmy, wymóg zalogowania, wyłączone napisy lub ograniczenie dostępu przez YouTube mogą uniemożliwić odczyt. Biblioteka [youtube-transcript-api](https://github.com/jdepoix/youtube-transcript-api) korzysta z nieoficjalnego interfejsu, którego dostępność może się zmieniać. Spróbuj później, wybierz inny film albo wgraj własne nagranie.
- **Napisy są dostępne, ale film nie startuje.** Sprawdź możliwość osadzenia filmu i ustawienia automatycznego odtwarzania w przeglądarce. Dostęp do napisów i możliwość odtwarzania w osadzonej ramce są niezależne.
- **Różnice w czasie.** Przy samym linku czas projektu wyznacza koniec ostatniej wypowiedzi w napisach. Film może trwać dłużej. Napisy automatyczne mogą zawierać opóźnienia lub łączyć wypowiedzi. Stałą różnicę możesz skorygować suwakiem przesunięcia.
- Aplikacja jest lokalna, dla jednego użytkownika. Nie udostępniaj portów publicznie. Używaj jednego procesu Uvicorna. Po przerwaniu serwera uruchom ponownie niedokończony krok.
- Jeśli aplikacja zgłasza brak FFmpeg, otwórz nowy terminal po instalacji i sprawdź PATH. Jeśli model nie został jeszcze pobrany, połącz się z internetem i powtórz krok. Dla języka japońskiego dostępna jest synteza Edge TTS.
- Długie nagrania wymagają pamięci na zdekodowane próbki, zwłaszcza w trybie YouTube. Limit rozmiaru dotyczy skompresowanego pliku. Opóźnienia Bluetooth, obciążenie komputera i ograniczenia osadzania filmu mogą wpływać na odtwarzanie.
- Rozpoznawanie i tłumaczenie mogą mylić słowa. Po poprawce oryginału sprawdź również przekład. Jeśli przekład jest dłuższy, kolejne kwestie mogą rozpocząć się później. Podświetlanie słów jest przybliżone.
