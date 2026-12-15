# Weryfikacja projektu

## Wyniki na Windows

Środowisko testowe obejmowało 64-bitowy Windows, Python 3.12.13, Node.js 24.13.1, Chrome, FFmpeg i kartę GeForce RTX 3060 Ti. Skrypt PowerShell uruchomił Uvicorna i Vite również w kopii bez gotowych katalogów `.venv` i `node_modules`. Pakiety i modele mogły korzystać z lokalnej pamięci podręcznej.

| Próba | Wynik |
|---|---|
| pytest bez ciężkich modeli | 107 zaliczonych |
| pytest z prawdziwymi modelami | 7 zaliczonych, 1 pominięty z powodu braku wag XTTS-v2 |
| Vitest | 51 zaliczonych |
| Ruff, ESLint, Prettier, TypeScript i kompilacja Vite | Przeszły |
| Ekrany od 320 do 1440 px | Sprawdzono szerokość strony, edycję i tryby jasny oraz ciemny |
| MP3, WAV, M4A, OGG | Dekodowanie do WAV 16 kHz, mono, PCM 16-bit |
| Whisper | Small działał na CPU i po dodaniu cuBLAS na GPU. Dodatkowo sprawdzono Tiny na GPU |
| Tłumaczenie EN → PL | NLLB przetłumaczył pięć segmentów bez sieci po pobraniu modelu |
| Synteza polska | Edge TTS wygenerował dźwięk Zofii i Marka, Piper głosy Gosi i Darkmana, Matcha v2 oba polskie głosy |
| Napisy | libVLC 3.0.24 wyświetlił pięć napisów EN i pięć PL w odpowiednich przedziałach. W dziesięciu sprawdzonych przerwach nie było napisów |
| YouTube | Osadzenie, start głosu, pauza, wznowienie, dwa kierunki przewijania, regulacja głośności i zapis przesunięcia zadziałały w Chrome |

## Nagrania próbne

W angielskim nagraniu rozpoznano pięć segmentów. Po zmianie *bolt* na *boat* w drugim zdaniu i odświeżeniu strony poprawka była widoczna. Lokalny model przetłumaczył początek zdania jako „Mała łódź opuszcza port”. Oryginał, ścieżka głosu i miks trwały w przybliżeniu 20,664 s.

W polskim dialogu wykryto cztery segmenty dwóch mówców w kolejności 1, 2, 1, 2. Przypisano głosy Gosia i Darkman. Obie ścieżki wynikowe miały około 20,367 s. W żadnym z dziewięciu segmentów obu próbek lektor nie wystartował przed oryginalnym czasem. Sprawdzono pobranie obu MP3, obu SRT i TXT.

## Synchronizacja

W teście z oficjalnym odtwarzaczem sprawdzono planowanie na zegarze Web Audio. Po przewinięciu do 13,671 s odtworzono fragment zaczynający się przy 12,300 s od pozycji 1,371 s. Po cofnięciu do 4,706 s odtworzono fragment z 3,840 s od pozycji 0,866 s. W ciszy odtwarzacz zgłosił głośność 80%, po powrocie mowy 25%.

Próbka z lektorem i film demonstracyjny miały niezależną treść. Test sprawdzał sterowanie czasem. Próg 150 ms sprawdzono w Vitest na kontrolowanym zegarze. Nie mierzono opóźnienia głośników ani zgodności treści z obrazem.

## Dwa źródła na ekranie startowym, testy wersji 7

- W Chrome sprawdzono wklejenie adresu skróconego z dodatkowym parametrem. Aplikacja wysłała jedno żądanie utworzenia zadania z samym identyfikatorem filmu. Dla publicznego filmu z angielskimi napisami zaimportowała 5 fragmentów, wykonała tłumaczenie NLLB i syntezę Piper Darkman. Odtwarzacz uruchomił się automatycznie. Web Audio zarejestrowało start wszystkich 5 fragmentów. Po odświeżeniu wystarczył przycisk „Odtwórz z lektorem”.
- Pobrano MP3 lektora, SRT oryginału i tłumaczenia oraz TXT. Dwa zdania przekroczyły dostępny czas, co aplikacja oznaczyła ostrzeżeniem. Ostatni napis kończył się w 18,881 s, a MP3 z pełną końcówką głosu w 19,453 s. Przy odtwarzaniu filmu wszystkie pięć źródeł Web Audio zakończyło się naturalnie. Czasy napisów nie muszą odpowiadać rzeczywistym granicom mowy.
- Zweryfikowano też wklejenie pliku MP3 przez zdarzenie schowka w Chrome, jego transkrypcję, korektę, tłumaczenie i syntezę głosem Gosia. Dostępnych było pięć plików do pobrania, w tym miks oryginału i lektora. Przełączanie źródła przed rozpoczęciem zadania zachowało wybrany plik.
- Sprawdzono szerokość obu formularzy w przedziale 320–1440 px, odrzucenie obcej domeny, anulowanie automatycznego zadania, komunikat o niedostępnym filmie oraz powrót do wyboru pliku. Testy API z atrapami obejmują też brak napisów, odmowę dostępu, polskie napisy oraz brak miksu, klonowania i rozpoznawania mówców dla samego linku.

## Zakres pozostałych testów

- Dla DeepL i OpenAI użyto atrap odpowiedzi SDK. Nie wykonano płatnych żądań.
- Dla Coqui sprawdzono przygotowanie próbki i przepływ przez mały model testowy. Ocena podobieństwa barwy głosu wymaga właściwych wag XTTS-v2.
- Na Linux x64 i macOS z Apple Silicon sprawdzono rozwiązywanie zależności. Testy aplikacji w przeglądarce wykonano na Windows.

## Studio i animacja

- W Chrome sprawdzono formularze przy szerokościach 320–1920 px, powrót do wcześniejszego etapu z menu na małym ekranie, pomoc, ręczną zmianę motywu oraz zapamiętanie go po odświeżeniu.
- Po wyłączeniu animacji i przy systemowym ograniczeniu ruchu kolejne odczyty obrazu Canvas były identyczne. Po wznowieniu animacji obraz się zmieniał.
- Przewijanie na wykresie pliku demonstracyjnego działało myszą i z klawiatury. Wskazanie 65% czasu wybrało 13,435 s przy długości 20,664 s. Zweryfikowano również zatrzymywanie dźwięku po wyjściu z odtwarzacza.
- Powtórzono oba scenariusze w przeglądarce. Próbka MP3 przeszła przez transkrypcję, korektę, tłumaczenie i syntezę do pięciu plików. Wklejenie linku uruchomiło jedno zadanie, automatyczny start lektora i cztery eksporty. Po odświeżeniu strony zadziałał ręczny start odtwarzacza.

## Historia i wersje

- Przed i po ponownym uruchomieniu serwera sprawdzono obecność 11 wcześniejszych projektów. Testy SQLite na tymczasowych katalogach objęły import starego formatu, odzyskanie przerwanego zadania, pominięcie uszkodzonych danych, zachowanie nazw po restarcie, filtrowanie, wyszukiwanie polskich znaków i stronicowanie.
- W Chrome sprawdzono panel historii przy szerokościach 320–1920 px, powrót do otwartego projektu, zmianę nazw oraz filtrowanie. MP3 pobrane bezpośrednio z historii porównano bajt po bajcie z nagraniem w katalogu projektu.
- Na osobnej bazie testowej sprawdzono pełny przebieg od załadowania próbki MP3 przez Whisper, tłumaczenie i Piper do ponownego wygenerowania. Zmiana głosu Gosia na Darkman i poprawka przekładu trafiły do nowej wersji. Ponowienie dla zapisanych napisów YouTube otworzyło odtwarzacz i nie utworzyło miksu.
- Sprawdzono zapis zmian przed przełączeniem projektu, wznowienie wersji roboczej, syntezę pojedynczego zmienionego zdania i powrót do wersji źródłowej. Pliki wcześniejszego projektu zachowały identyczne sumy SHA-256. Testy obejmują również błąd syntezy, niedostępną kolejkę i system plików bez dowiązań twardych.

## Język źródłowy, całość tekstu i Matcha v2

- W teście z wieloma ścieżkami automatycznymi arabski był na pierwszym miejscu, a angielski na czwartym. Import wybrał wskazany w metadanych angielski. Porównanie słów napisów źródłowych po usunięciu oznaczeń muzyki i tekstu segmentów dało identyczną kolejność i liczbę słów. Sprawdzono także ręczne wymuszenie języka, odmowę przy niedostępnej ścieżce i typowy film z jedną ścieżką domyślną.
- Po wklejeniu adresu filmu próbnego powstało jedno żądanie utworzenia zadania z identyfikatorem i głosem. Chrome odtworzył wszystkie cztery kwestie z Matcha v2. Testy aplikacji objęły też odczyt pełnego tekstu, zmianę źródła w nowej wersji, odsłuch próbki żeńskiej oraz pobranie MP3, obu SRT i TXT. Szerokości 320–1440 px sprawdzono przy rozwiniętym tekście i formularzu.
- Osobny test przeszedł od wczytania pliku audio przez transkrypcję i tłumaczenie po syntezę żeńskim głosem Matcha v2. Wynik zawierał pięć plików. Test integracyjny NLLB sprawdza m.in. zachowanie drugiego zdania, które wcześniej ginęło przy wspólnym tłumaczeniu.
- Dla próbki 2,5 s przy tempie 1× wykonano oba dłuższe nagrania Matcha. W MP3 lektora i miksie zachowały się końcowe słowa. Sprawdzono pełną długość, rozdzielenie kolejnych kwestii, zgodność harmonogramu z manifestem i anulowanie po przewinięciu. Symulacja naturalnego końca filmu pozwoliła dokończyć dłuższą wypowiedź w Web Audio.

## Synchronizacja według czasów słów

- Porównanie publicznych napisów z dwoma wygenerowanymi ścieżkami wykazało zgodną kolejność i liczbę słów. Sprawdzono czasy pierwszego i ostatniego słowa każdej kwestii, początek odtwarzania według manifestu, brak nakładania się głosów, kompletność obu SRT i długość końcowego MP3. Zachowano poprzednią wersję oraz cały tekst ręcznie poprawionego przekładu.
- W Chrome sprawdzono przyciski **Później**, **Wcześniej**, zerowanie, wartości skrajne i powrót do zapisanego ustawienia po odświeżeniu. Kontrolki mieściły się na ekranach od 320 do 1440 px.
- W osadzonym odtwarzaczu YouTube sprawdzono początek filmu, pauzę, wznowienie i przewijanie w obu kierunkach. Przy dłuższym odtwarzaniu Chrome w trybie bezokienkowym zgłaszał błąd 5 odtwarzacza, także przy wyłączonym lektorze. W tych warunkach nie udało się potwierdzić ciągłego odtwarzania tego filmu do końca.
- W osobnej próbie w Chrome z kontrolowanym zegarem filmu i rzeczywistymi plikami głosu Web Audio odtworzył wszystkie fragmenty w kolejności do końca. Vitest sprawdza małe skoki czasu, zgrubne odczyty zegara, narastające wyprzedzenie i przestoje podczas odtwarzania. Pomiary dotyczą wywołań Web Audio względem zegara filmu. Nie mierzą opóźnienia głośników ani dokładności napisów względem mowy.
