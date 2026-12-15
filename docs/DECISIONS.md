# Decyzje projektowe

## 0. Uruchomienie

- Aplikacja ma własne repozytorium i środowisko w katalogu `lektor-app`. Zalecamy Pythona 3.12 ze względu na dostępność bibliotek audio. Skrypty używają uv lub standardowego venv.
- Frontend wywołuje względne adresy `/api`. Proxy Vite przekazuje ruch do Uvicorna na 127.0.0.1. Oba serwery działają lokalnie.
- Manrope jest instalowany z npm i serwowany lokalnie. Układ ma jeden aktywny krok, aby na małym ekranie pozostało miejsce na edycję i odsłuch.

## 1. Dźwięk i transkrypcja

- Jedna kolejka w pamięci, jeden wątek roboczy. Dzięki temu równoległe zadania nie ładują kilku dużych modeli jednocześnie. Pliki statusu i segmentów są podmieniane atomowo. Po restarcie użytkownik widzi informację o przerwanym etapie.
- Oryginalna nazwa służy wyłącznie do wyświetlania. Na dysku używamy losowego UUID, kontrolowanych nazw i listy dozwolonych formatów. FFmpeg dekoduje wskazany format i przygotowuje PCM 16 kHz mono. Do Whispera trafia tablica próbek, co unika powtórnego dekodowania w PyAV.
- CUDA w nagłówku oznacza wykryte urządzenie. Jeśli brakuje bibliotek wykonawczych, Whisper ponawia operację na CPU z int8. Model jest ładowany leniwie. Postęp STT wynika z czasu końca rozpoznanych segmentów, ponieważ ich liczba nie jest znana przed analizą.
- Próbkę angielską wygenerowano głosem Jenny z Edge TTS. SRT używa UTF-8 i zaokrągla czas do milisekundy przed podziałem na jednostki.
