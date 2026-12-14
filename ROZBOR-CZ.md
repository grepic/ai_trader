# Rozbor 5 projektů: co chybí a jak je dokončit (14. 12. 2026)

Prošel jsem kód, dokumentaci, historii commitů a původní zadání (z tvých dřívějších sessions s Claude Code). Nic jsem zatím neměnil ani neinstaloval, rozbor je jen čtení kódu. Podrobné rozbory s odkazy na konkrétní řádky jsou v angličtině vedle tohoto souboru (`printify.md`, `snapprint.md`, `tower-defense.md`, `vaultx.md`, `ai-trader.md`).

**Celkově:** u všech pěti projektů dokumentace tvrdí „hotovo / production ready“, ale ani jeden zatím nefunguje od začátku do konce. Kostra a velká část logiky existuje, chybí propojení, opravy chyb a skutečné napojení na služby.

---
## 5. AI Trader (repo `ai_trader`, „Market Sentinel AI“)

**Původní zadání (12. 5. 2026):** anglická specifikace v 18 bodech: AI asistent pro obchodování s akciemi, nejdřív jen papírové (fiktivní) obchody, broker Alpaca, AI přes OpenAI-kompatibilní rozhraní, upozornění na Telegram a e-mail, dashboard v Reactu.

**Co funguje:** backend se všemi tabulkami a endpointy, 7 plánovaných úloh, 123 testů, dashboard s 10 stránkami. Bez AI klíče se rozhoduje jen podle klíčových slov.

**Kritické problémy bezpečnosti:**
1. Tlačítka Pauza a Nouzové zastavení obchodování **nezastaví** (dashboard a plánovač mají každý svou kopii stavu) a restart nouzové zastavení tiše zruší.
2. Přepínač papírový/ostrý účet nerozhoduje, kam jdou příkazy. S ostrými klíči Alpaca by šly skutečné příkazy, i když dashboard ukazuje „Paper“.
3. Denní limit ztráty a limit obchodů na titul nikdy nezaberou. Jediná fáma může spustit obchod. Signál „HOLD“ může poslat prodej.
4. Žádné přihlášení k API, databáze je otevřená.

**Proč s výchozím nastavením nikdy neobchoduje:** limit 25 $ na obchod je pod cenou každé akcie ve výchozím seznamu (kupuje jen celé kusy); bez AI klíče jistota max. ~68 při požadovaných 80; s Alpaca se ceny čtou ze špatného serveru a vrací 0.

**Další:** falešné zprávy označené jako „Reuters“ a „Bloomberg“ běží i se skutečnými klíči, každý obchod se počítá jako výhra, backtest ignoruje strategii, Docker start padá.

**Plán:** 27 kroků. Nejdřív bezpečnost (sdílený stav uložený v databázi, povolený jen papírový server Alpaca, oprava nákup/prodej, přihlášení), pak aby to celé běželo na papírovém účtu, pak zbytek specifikace a 1–3 měsíce papírového obchodování. Ostré obchodování nechat v kódu zablokované. Není to finanční poradenství.


## Co potřebuju od tebe

**Hned, abych mohl začít opravovat:** souhlas s instalací knihoven, které projekty uvádějí (npm/pnpm balíčky pro SnapPrint a VaultX, pip balíčky z requirements pro Printify a AI Trader, .NET SDK pro tower defense). Bez nich nejde nic zkompilovat ani otestovat.

**Později, postupně (nic z toho nezakládám ani nekupuju bez tebe):**
- **Printify:** API token a rozhodnutí, na co je „My new store“ napojený; které produkty a velikosti a jaká marže.
- **SnapPrint:** testovací klíče Stripe, kde poběží server (hosting, doména), účet Expo.
- **Tower defense:** Unity s modulem pro Android u tebe a telefon na testování; styl grafiky.
- **VaultX:** rozhodnutí, jestli zůstane jen demo bez skutečných peněz.
- **AI Trader:** klíč k AI, papírové klíče Alpaca, zdroj zpráv.

## Doporučené pořadí

1. Printify obchod (nejblíž k reálnému použití, máš živý obchod).
2. SnapPrint Pro (používá stejné Printify napojení).
3. AI Trader: hlavně bezpečnostní opravy, než ho kdokoli pustí.
4. Tower defense: webová verze ke hraní + oprava CI.
5. VaultX jako sandbox demo.

Každý projekt dělám v samostatné větvi, do main sloučím až na tvé ano.

Podrobný rozbor (anglicky, s odkazy na řádky kódu): ROZBOR.md
