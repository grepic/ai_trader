# Market Sentinel AI — rozbor a co bylo dodělané

Stav k 14. 12. 2026, větev `ai-trader-dokonceni`.

> Pořád platí: jen papírové obchodování (paper), žádné skutečné peníze.
> `PAPER_TRADING_ONLY=true` a `REAL_TRADING_ENABLED=false` zůstávají výchozí.
> Aplikace navíc odmítne spustit Alpaca s ostrou adresou, když je zapnutý paper režim.

## Původní zadání

Projekt vznikl 12.–13. 5. 2026 podle anglického zadání „Market Sentinel AI“ (18 částí):
sběr zpráv, ověření zdrojů, AI analýza, rizikový engine, paper trading přes Alpacu,
reporty, dashboard, backtest. Kostra byla hotová, ale řada věcí jen vypadala hotově.

## Co bylo špatně (a je opravené)

### Bezpečnost a řízení
1. **Tlačítko Pause / Emergency stop nezastavilo bota.** API a plánovač měly každý svůj
   rizikový engine. Teď je jeden sdílený a jeho stav se ukládá do databáze, takže
   vydrží i restart.
2. **Emergency stop nešel zrušit.** Přibylo tlačítko Reset (bot zůstane pozastavený,
   dokud nedáš Resume).
3. **Žádné přihlášení k ovládání.** Kdokoli s přístupem k dashboardu mohl bota pouštět.
   Teď lze nastavit `API_TOKEN`; bez něj nejdou změny (pause, stop, limity, watchlist).
4. **Databáze a Redis byly vystavené do sítě** (porty 5432 a 6379). Teď jsou jen uvnitř
   Dockeru a API jen na tomhle počítači.

### Obchodování na falešných zprávách
5. **Demo zprávy (vymyšlené „SEC“ a „Reuters“) běžely vždy** a bot podle nich obchodoval.
   Teď běží jen s `DEMO_MODE=true` a jsou všude označené `[DEMO]`.
6. **Potvrzení z více zdrojů nikdy nefungovalo.** Teď se zpráva porovná se zprávami
   za posledních 24 hodin; počítá se jen jiný vydavatel se stejnou událostí a vyzněním.
   Bez nezávislého potvrzení je výsledek jen upozornění, ne obchod.
7. **Chyběly skutečné zdroje.** Přibyly SEC EDGAR (8-K, zdarma), kalendář výsledků
   z Alpha Vantage a X (Twitter).

### Rizika (podle zadání chyběla nebo nefungovala)
8. **Denní limit ztráty byl mrtvý** — nic do něj nezapisovalo. Teď se počítá ze
   skutečně uzavřených obchodů (FIFO).
9. **Limit $25 na obchod zablokoval všechny akcie dražší než $25.** Teď se kupují
   zlomky akcií.
10. **Násobek velikosti ze strategie se aplikoval až po kontrole rizik.** Teď před ní.
11. **Prodej bez pozice = short na Alpace.** Teď se prodává jen to, co bot drží.
12. Nové kontroly ze zadání: max obchodů za den a na ticker, max expozice na ticker,
    pauza mezi obchody, spread, extrémní volatilita, potvrzení cenou a objemem,
    otevírací doba burzy včetně svátků.
13. Limity jdou měnit z dashboardu, ale **jen přísněji** než v `.env`.

### Broker a výsledky
14. Stop-loss a take-profit uzavíraly pozice bez záznamu objednávky. Opraveno.
15. Stav objednávek z Alpaky se nikdy neaktualizoval. Teď každou minutu.
16. Cena z Alpaky se brala ze špatné adresy. Opraveno (snapshot endpoint).
17. Zisk a ztráta se párovaly s prvním nákupem a statistika výher byla falešná
    (vždy výhra). Teď FIFO a skutečné výsledky.
18. Mock broker po restartu zapomněl pozice. Teď je obnoví z uložených objednávek.

### Backtest
19. **Backtest byl náhodný** (vstupy losované, i víkendy). Teď přehrává uložené AI
    signály přes denní ceny z Yahoo, se stejnými limity a výstupy jako živé obchodování.
    Když signály nejsou, použije cenovou a objemovou náhradu a výsledek to řekne.
    Když nejsou ceny, použije syntetické a výsledek to také řekne.

### Build
20. Testy nešly spustit (chybějící `greenlet`, chyba v `rate_limit.py`) a sahaly na internet.
21. Frontend nešel sestavit (chyba typu v `Card`). WebSocket neměl proxy. Chyběl lockfile.

## Co zůstává otevřené

- **Kontrola protichůdných signálů** (zadání ji chce) není hotová.
- **Nastavení notifikací z dashboardu** není (Telegram a e-mail jdou jen přes `.env`).
- Reddit a StockTwits jsou pořád jen kostra.
- Redis se nepoužívá (může zůstat, nebo pryč).
- Backtest bere denní ceny; zprávy během dne neumí přesně načasovat.
- Pravidlo bez AI klíče: kupuje až od jistoty 75, ale práh obchodu je 80,
  takže bez OpenAI klíče obchoduje jen s velmi silným potvrzením. To je záměr.

## Jak to spustit

```bash
cp .env.example .env      # doplň klíče, nastav API_TOKEN
docker compose up -d
```

Na první vyzkoušení: `DEMO_MODE=true` a `MOCK_MARKET_ALWAYS_OPEN=true`, bez Alpaca klíčů
(použije se mock broker). Potom obojí vypnout.

Testy: `cd backend && pytest` (běží bez internetu).

Ostré obchodování nedoporučuji zapínat, dokud paper běh nejede aspoň pár týdnů bez chyb.
