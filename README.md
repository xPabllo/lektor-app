# AI Lektor

## Test ręczny synchronizacji YouTube

1. Użyj własnego filmu z możliwością osadzenia i identycznego nagrania audio. Wybierz kilka wyraźnych wypowiedzi rozdzielonych ciszą. Wgraj nagranie, popraw tekst, przetłumacz i wygeneruj lektora.
2. W kroku **YouTube** wklej adres, kliknij **Wczytaj film**, potem **Włącz lektora**. Poczekaj na załadowanie fragmentów. Zacznij z przesunięciem 0,0 s.
3. Uruchom film. Zatrzymaj go w środku wypowiedzi na kilka sekund. Lektor ma natychmiast zamilknąć. Po wznowieniu powinien kontynuować od środka zdania.
4. Przewiń podczas odtwarzania do środka późniejszego zdania, potem do wcześniejszego. W obu przypadkach stary głos powinien zniknąć, a pod filmem powinny pojawić się odpowiednie teksty. Powtórz po pauzie oraz przy buforowaniu.
5. Przy prędkości 1× porównaj czas startu ze znacznikiem `start` w `/api/jobs/{id}/manifest`. Przy wejściu w środek zdania uwzględnij pozycję wewnątrz bufora. Cel to różnica poniżej 150 ms. Test Vitest sprawdza ją na kontrolowanym zegarze. Do oceny rzeczywistego toru audio użyj własnego materiału z jednoczesnym sygnałem wizualnym i dźwiękowym.
6. Sprawdź głośność filmu 25% i lektora 100%. Włącz inteligentne ściszanie i posłuchaj, czy w przerwie film wraca do 80%. Zmień przesunięcie na +0,5 s, otwórz film ponownie i sprawdź, czy wartość się zachowała. Przycisk **Wyzeruj przesunięcie** przywraca 0,0 s.

Próbka `demo.mp3` jest niezależnym nagraniem. Może posłużyć do sprawdzenia zegara i sterowania z dowolnym filmem, ale sens zdań będzie zgodny z obrazem tylko dla odpowiadającego im materiału.
