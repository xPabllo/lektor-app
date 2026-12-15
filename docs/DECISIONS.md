# Decyzje projektowe

## 0. Uruchomienie

- Aplikacja ma własne repozytorium i środowisko w katalogu `lektor-app`. Zalecamy Pythona 3.12 ze względu na dostępność bibliotek audio. Skrypty używają uv lub standardowego venv.
- Frontend wywołuje względne adresy `/api`. Proxy Vite przekazuje ruch do Uvicorna na 127.0.0.1. Oba serwery działają lokalnie.
- Krój pisma jest instalowany z npm i serwowany lokalnie. Układ ma jeden aktywny krok, aby na małym ekranie pozostało miejsce na edycję i odsłuch.

## 1. Dźwięk i transkrypcja

- Jedna kolejka w pamięci, jeden wątek roboczy. Dzięki temu równoległe zadania nie ładują kilku dużych modeli jednocześnie. Pliki statusu i segmentów są podmieniane atomowo. Po restarcie użytkownik widzi informację o przerwanym etapie.
- Oryginalna nazwa służy wyłącznie do wyświetlania. Na dysku używamy losowego UUID, kontrolowanych nazw i listy dozwolonych formatów. FFmpeg dekoduje wskazany format i przygotowuje PCM 16 kHz mono. Do Whispera trafia tablica próbek, co unika powtórnego dekodowania w PyAV.
- CUDA pod panelem oznacza wykryte urządzenie. Jeśli brakuje bibliotek wykonawczych, Whisper ponawia operację na CPU z int8. Model jest ładowany leniwie. Postęp STT wynika z czasu końca rozpoznanych segmentów, ponieważ ich liczba nie jest znana przed analizą.
- Próbkę angielską wygenerowano głosem Jenny z Edge TTS. SRT używa UTF-8 i zaokrągla czas do milisekundy przed podziałem na jednostki.

## 2. Korekta i tłumaczenie

- Identyfikator projektu znajduje się po znaku `#` w adresie strony. Po odświeżeniu aplikacja pobiera zapisany stan z dysku. Zapis jest jawny i wykonywany także przy zmianie kroku. API przyjmuje poprawki tekstu, odrzuca modyfikacje czasów i odświeża eksport.
- Zmiana tekstu oryginalnego pozostawia dotychczasowe tłumaczenie do oceny użytkownika. Zmiana tłumaczenia unieważnia dźwięk danego segmentu i gotowy MP3. Całościowe tłumaczenie zastępuje poprzednie dopiero po powodzeniu wszystkich segmentów.
- Domyślna kolejność dostawców to DeepL z kluczem, potem NLLB. OpenAI można wybrać po ustawieniu klucza. Model otrzymuje sąsiednie zdania jako kontekst. Gdy języki są identyczne, kopiujemy tekst.
- NLLB korzysta z lokalnej kopii modelu 600M z Hugging Face i mapowania kodów Whispera na język i alfabet. Przy pierwszym użyciu potrzeba internetu. Zdalni dostawcy otrzymują tekst, dlatego interfejs rozróżnia ich od trybu lokalnego.

## 3. Synteza i czas

- Edge TTS udostępnia głosy online. Piper zapisuje raz pobrane modele w `data/models/piper`. Głosy pochodzą z listy dozwolonych identyfikatorów. Odsłuch próbki używa stałego zdania w języku docelowym.
- Czas mierzymy po zdekodowaniu MP3, aby pominąć wypełnienie dodane przez koder. Korzystamy z ciszy do początku następnego zdania. Ostatnie ma dodatkową sekundę. Filtr atempo nie zmienia wysokości głosu.
- Kolejna wypowiedź zaczyna się po zakończeniu poprzedniej. Nadmiar przesuwa przyszłe fragmenty, a przerwy pochłaniają opóźnienie. Oryginalne czasy są niezmienne. Manifest i MP3 używają wyliczonych czasów odtwarzania.
- Miks powstaje w blokach po 30 sekund, żeby ograniczyć kopiowanie długiej ścieżki. FFmpeg normalizuje głośność do poziomu docelowego −16 LUFS. Czas eksportu obejmuje pełną ostatnią wypowiedź. Nadmiar jest oznaczony ostrzeżeniem.
- Robocze pliki syntezy pozostają w katalogu tymczasowym do zakończenia miksu. Regeneracja pobiera z silnika tylko zmieniony fragment i ponownie oblicza harmonogram całości.

## 4. Synchronizacja z YouTube

- Przeglądarka osadza film przez oficjalne IFrame Player API. W projekcie utworzonym z pliku źródłem transkrypcji jest nagranie użytkownika. Późniejsze wklejenie adresu w odtwarzaczu wiąże go z przygotowaną ścieżką wyłącznie w przeglądarce.
- W trybie pliku po kliknięciu „Włącz lektora” powstaje AudioContext. Cztery równoległe zadania dekodują cały manifest do AudioBuffer. Dzięki temu przewijanie nie wymaga następnego pobrania. Kosztem jest zużycie pamięci przy długich filmach.
- Zegar YouTube steruje czasem nagrania. Co 80 ms planujemy na zegarze Web Audio starty z wyprzedzeniem 250 ms. Kursor zastępuje zbiór odtworzonych zdań. Pauza, buforowanie, zmiana szybkości lub przewinięcie resetują aktywne źródła. W etapie 11 dodaliśmy obsługę niewielkich skoków i przestojów zegara. Powrót w środek zdania wykorzystuje przesunięcie wewnątrz bufora.
- Dodatnie przesunięcie przyspiesza lektora względem filmu. Wartość jest zapamiętywana osobno dla każdego identyfikatora YouTube. Płynne ściszanie reguluje głośność filmu, GainNode reguluje głos. Słowa tłumaczenia są podświetlane proporcjonalnie do czasu zdania, bo silniki mowy nie udostępniają jednolitych czasów słów.

## 5. Odporność i zgodność

- Vite może wystartować przed Uvicornem. Interfejs ponawia kontrolę gotowości oraz pojedyncze nieudane odczyty statusu. Kod startowy pozostaje wspólny dla obu systemów, żeby wystarczyła jedna komenda.
- Na Windows używamy standardowego modułu venv do utworzenia środowiska również wtedy, gdy uv dostarcza interpreter. W ten sposób omijamy kłopot z zapisem zasobów PE w ścieżkach Windows. Opcjonalny pakiet cuBLAS można doinstalować tylko na stanowiskach z NVIDIA.
- Na małych ekranach użytkownik otwiera listę etapów z górnej belki. Domyślny motyw wynika z preferencji systemu. Testy API zapisują dane w tymczasowych katalogach niezależnych od zadań użytkownika.

## 6. Funkcje dodatkowe

- FFmpeg tworzy drugi plik MP3 z oryginalnego nagrania i wygenerowanego lektora. Amplituda oryginału wynosi 25%, a limiter chroni przed przesterowaniem. Głośność odtwarzacza YouTube jest ustawiana niezależnie.
- Diaryzacja korzysta z publicznego [WeSpeaker ResNet34](https://huggingface.co/Wespeaker/wespeaker-voxceleb-resnet34) w ONNX Runtime na CPU. Dla segmentu bierzemy do 10 sekund dźwięku. Porównujemy wektory cech głosu z centrami grup według podobieństwa cosinusowego z progiem 0,38. Numeracja odpowiada kolejności pojawienia się osób. Limit wynosi osiem grup. Krótsze fragmenty mogą dziedziczyć etykietę. Wektory nie trafiają do plików zadania. Wybór kilku głosów jest opcjonalny.
- Próbkę dialogu wygenerowano naprzemiennie głosami Piper Gosia i Darkman. Można na niej pokazać rozróżnianie rozmówców bez dodatkowych nagrań.
- XTTS pozostaje oddzielną opcją wymagającą lokalnych wag. Domyślna instalacja nie pobiera tych wag ani nie wyraża zgody na warunki korzystania z modelu.

## 7. Dwa źródła nagrania

- Wybór źródła na pierwszym ekranie rozdziela dwa zastosowania. Własny plik można wybrać z dysku, przeciągnąć lub wkleić ze schowka. Dla linku dostępne napisy z czasami wypowiedzi zastępują transkrypcję Whispera.
- Przeglądarka wysyła do `POST /api/jobs/youtube` identyfikator filmu, ustawienia lokalnego głosu i opcjonalnie język oraz identyfikator wersji źródłowej. Obie strony sprawdzają jego format. Klient [youtube-transcript-api](https://github.com/jdepoix/youtube-transcript-api) korzysta z publicznych metadanych i napisów. Połączenia ograniczamy do niezbędnych ścieżek HTTPS w YouTube, z limitem czasu i bez logowania. Film odtwarza oficjalny odtwarzacz. Jeśli YouTube ogranicza dostęp do napisów, można skorzystać z własnego pliku.
- Gdy dostępne są napisy ręczne w języku wykrytym na podstawie ścieżki automatycznej, mają one pierwszeństwo. Import usuwa opisy dźwięków, łączy sąsiednie fragmenty wypowiedzi i ogranicza koniec nakładających się napisów do początku następnej wypowiedzi. Po imporcie czasy źródłowe pozostają stałe.
- Domyślny wybór lokalnego NLLB i polskiego głosu Matcha v2 pozwala wygenerować lektora bez kluczy API. Dla napisów po polsku pomijamy tłumaczenie. Użytkownik może zmienić tekst, język i głos po otwarciu odtwarzacza.
- Odczyt napisów, tłumaczenie i synteza działają kolejno jako jedno zadanie. Wspólny pasek pokazuje postęp, edycja pozostaje zablokowana do zakończenia pracy. Anulowanie zatrzymuje zadanie w najbliższym punkcie kontroli, np. po zakończeniu bieżącego żądania lub segmentu. Gotowe etapy są zapisywane lokalnie.
- Koniec ostatniego napisu określa długość projektu z linku. Przy dobieraniu tempa ostatniej wypowiedzi nie zakładamy dodatkowej sekundy ciszy po napisie. Zbyt długie zdanie może wystawać poza koniec filmu. Przy naturalnym końcu filmu Web Audio kończy wszystkie pozostałe kwestie. Pauza nadal natychmiast zatrzymuje głos. Eksport MP3 z linku zachowuje całą końcówkę głosu. Brak oryginalnego nagrania wyklucza miks, odsłuch źródła w tabeli, klonowanie i rozpoznawanie mówców.
- Wklejenie linku lub zatwierdzenie formularza inicjuje Web Audio w czasie gestu użytkownika. Po syntezie odtwarzacz przejmuje przygotowany kontekst. Gdy przeglądarka zablokuje autostart lub użytkownik odświeży stronę, odtwarzanie można rozpocząć jednym przyciskiem.

## 8. Wygląd studia i ruch

- Ciemny nagłówek, wspólna nawigacja i ten sam układ panelu roboczego łączą etapy od wyboru źródła po odsłuch. Pomarańczowy kolor wskazuje bieżący etap, wybraną zakładkę, postęp i główne działanie. Lokalny pakiet Geist zawiera polskie znaki.
- Fala to siatka punktów rysowana na Canvas 2D. Ruch kursora odkształca jej powierzchnię, a podczas pracy serwera animacja przyspiesza. Wartość procentowa na pasku pochodzi z bieżącego zadania.
- Podczas odsłuchu lokalnej próbki lub gotowego MP3 odtwarzacz odczytuje szczyty amplitudy z 1024 części nagrania. Po zdekodowaniu próbek dźwiękowych na wykresie widać przebieg całego nagrania, a poziom bieżącego fragmentu steruje falą w nagłówku. Ograniczenia 8 MiB i 180 sekund dotyczą dodatkowego dekodowania do wizualizacji. Podstawowy odtwarzacz korzysta z elementu audio.
- Rysowanie zatrzymuje się po przewinięciu nagłówka poza ekran, ukryciu karty lub wyłączeniu ruchu. Preferencje wyglądu są zapisywane lokalnie. Systemowe ograniczenie ruchu ma pierwszeństwo.

## 9. Historia i wersje lektora

- Wbudowany w Pythona moduł `sqlite3` zapewnia trwałe wyszukiwanie i numerowanie wersji bez konfiguracji oddzielnego serwera. `data/history.sqlite3` zawiera metadane. Duże pliki i teksty nadal są w katalogach projektów, dzięki czemu dotychczasowe adresy i eksporty pozostają dostępne. Własne nazwy są zapisywane w bazie bez zmiany nazw plików.
- Przy starcie serwer przegląda istniejące pliki `job.json`, odtwarza stan przerwanych zadań i uzupełnia indeks. Starsze projekty dostają numer 1. Gdy system plików nie podaje daty utworzenia katalogu, przy pierwszym imporcie używamy czasu modyfikacji pliku. Zapisujemy czas UTC i wyświetlamy go w strefie użytkownika. Sam przyrost procentów nie wymusza transakcji SQLite. Lista odczytuje aktualny stan z plików dla widocznej strony.
- `GET /api/history` zwraca projekty od najnowszego z podziałem na strony, filtrem źródła i wyszukiwaniem bez rozróżniania wielkości liter, także polskich (`casefold`). `PUT /api/history/{id}` ustawia nazwę wersji. Wartość `null` przywraca nazwę źródła.
- `POST /api/jobs/{id}/regenerate` tworzy nowy identyfikator i kolejną wersję w obrębie projektu. Wersja pamięta też bezpośrednie źródło, więc można tworzyć warianty od dowolnego wcześniejszego nagrania. Blokada zapisu i unikalny klucz w bazie zabezpieczają numerację. Kolejka uruchamia tylko syntezę, dopasowanie czasu i złożenie ścieżek. Błąd pozostawia dostęp do poprzedniego MP3 i tekstu nowej wersji.
- Zapis zmian tekstu gotowego projektu w interfejsie używa `POST /api/jobs/{id}/draft`. Bez faktycznej zmiany nie powstaje kopia. Zmiana tłumaczenia unieważnia wyłącznie powiązane fragmenty i złożone ścieżki nowej wersji. `PUT /api/jobs/{id}/segments` nadal służy do edycji bieżącej wersji roboczej. Pojedyncza regeneracja bez zmian tekstu aktualizuje bieżącą wersję.
- Pliki źródłowe i niezmienione nagrania łączymy dowiązaniami twardymi, jeśli obsługuje je system plików. W przeciwnym razie pliki są kopiowane. Nowe nagrania trafiają pod docelowe nazwy przez zastąpienie plików, dzięki czemu zawartość dowiązań w innych wersjach pozostaje bez zmian.

## 10. Wybór napisów, kompletność przekładu i brzmienie

- Kilka ścieżek automatycznych może pochodzić z różnych wersji językowych tego samego filmu. Ich kolejność na liście nie określa języka oryginału. Odczytujemy `defaultAudioTrackIndex` i identyfikator języka lub wskazaną ścieżkę napisów z metadanych już pobieranych przez bibliotekę. Użytkownik może wymusić inny język. Przy braku metadanych wykorzystujemy pojedynczą ścieżkę automatyczną, następnie angielskie napisy lub jedyny dostępny język. Gdy wybór pozostaje niejednoznaczny, prosimy o wskazanie języka. Napisy ręczne mają pierwszeństwo w wybranym języku.
- Przy imporcie składamy całe wypowiedzi z wierszy napisów. Przy granicy zdań wewnątrz napisu szacujemy czas podziału proporcjonalnie do liczby znaków. Zachowujemy powtórzenia i tekst w nawiasach poza rozpoznanymi opisami dźwięków. Edycja nie zmienia czasów oryginału.
- NLLB potrafił zgubić drugie zdanie. Teraz tłumaczymy każde zdanie i ponawiamy pracę nad mniejszymi częściami po osiągnięciu limitu tokenów. DeepL i OpenAI sprawdzają liczbę odpowiedzi. Zrezygnowaliśmy z funkcji skracania tekstu. Automatyczna kontrola kompletności nie zapewnia poprawności znaczeniowej przekładu.
- Dla polskich projektów wybraliśmy [Matcha-TTS-PL-Edge-v2](https://huggingface.co/machinekind/Matcha-TTS-PL-Edge-v2) od Machinekind. Aplikacja ładuje z przypisanej rewizji tylko konfigurację i trzy grafy ONNX na głos. Korzysta z fonemizatora eSpeak NG dołączonego do pakietu Piper i własnego kodu wnioskowania na CPU. Dla naturalniejszego brzmienia stosujemy zmienny rytm i nieco wolniejsze tempo niż w domyślnych ustawieniach modelu. Tekst do syntezy zawiera rozwinięcia wybranych skrótów i zapisu liczb. Oryginał oraz napisy pozostają bez tych zmian.
- Przed złożeniem ścieżki Matcha i Piper zapisują głos w WAV. Lektor ma 128 kb/s, a miks 192 kb/s i zachowuje kanały oryginału. Przyspieszenie jest ograniczone domyślnie do 1,15×. Eksport, manifest i odtwarzacz uwzględniają całą długość wypowiedzi. Koniec filmu nie blokuje zakończenia ścieżki lektora.

## 11. Synchronizacja lektora z początkiem wypowiedzi

- W jednym wierszu napisów może kończyć się jedno zdanie i zaczynać następne. Szacowanie granicy według liczby znaków ignorowało pauzy. Dla automatycznej ścieżki wybranej przez `youtube-transcript-api` pobieramy publiczny tekst w formacie JSON3 z tego samego adresu `/api/timedtext`. Gdy biblioteka nie udostępnia adresu albo brakuje obsługi formatu, korzystamy z dotychczasowego importu. Nadal działa lista dozwolonych adresów, a odmowa dostępu kończy próbę.
- Suma `tStartMs` i `tOffsetMs` wyznacza początek słowa. Przy czyszczeniu napisów zachowujemy pozycje słów w tekście. Przy dłuższej przerwie po przecinku lub podobnym znaku dzielimy wypowiedź na dwie kwestie. Próg 1,5 s dotyczy odległości między początkami słów. To przybliżenie uwzględnia też długość poprzedniego słowa.
- Jeśli krótki przekład wyraźnie wyprzedza koniec wypowiedzi, dopasowujemy tempo do czasu rozpoczęcia ostatniego słowa z zapasem 0,25 s. Zwalniamy maksymalnie o 10% i tylko przy nagraniach trwających co najmniej 2 s. Pozostawiamy wolne miejsce przed kolejną kwestią. Zasada dotyczy projektów ze znacznikami słów.
- Przed zaplanowanym startem odtwarzacz sprawdza ponownie czas filmu. Przy przestoju wstrzymuje kolejne fragmenty, a po wznowieniu kontynuuje głos. Silnik rozróżnia małe skoki pozycji od powtarzanych odczytów zegara. Przyciski **Później** i **Wcześniej** zmieniają zapisane dla filmu przesunięcie o 0,1 s.
- Nowy import zapisuje dokładniejsze czasy w oddzielnej wersji. Ponowienie syntezy z zapisanym tekstem zachowuje dotychczasowy podział, ręczne poprawki i czasy. Można je wykonać bez ponownego łączenia się z YouTube.
