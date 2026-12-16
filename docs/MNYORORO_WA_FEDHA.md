# Mnyororo wa Fedha (demo)

Ukurasa: `mnyororo-wa-fedha.html` (kando ya `app.html`). **Demo ya majaribio, si mfumo rasmi.** Data ya mfano imewekwa alama "Mfano (DEMO)".

## Njia ya fedha kwa kila mstari wa bajeti
Bajeti -> Kutolewa Hazina (tarehe, kiasi) -> Ahadi (LPO) -> Malipo -> Mpokeaji (akaunti, rejea ya benki) -> Uthibitisho wa kazi -> Mrejesho wa wananchi.

## Sheria za tahadhari
**Nyekundu**
- Malipo yamezidi fedha zilizotolewa Hazina.
- Malipo yamezidi ahadi (LPO).
- Malipo (% ya ahadi) yamezidi kazi iliyothibitishwa kwa zaidi ya pointi 15.
- Ripoti rasmi inatofautiana na uthibitisho wa eneo kwa pointi 30 au zaidi.
- Malalamiko 3 au zaidi kuhusu mradi uliolipwa.
- Malipo yamefika 80% au zaidi bila uthibitisho huru ("ZUIA malipo ya mwisho").

**Njano (angalia)**
- Ahadi au kilichotolewa kimezidi bajeti.
- Mpokeaji, akaunti au rejea ya benki haijakamilika.
- Tarehe ya kutolewa Hazina haipo.

Mfumo unaonyesha, **mkaguzi anaamua** (Wazi/Imefungwa pamoja na maelezo). Hauzuii malipo wenyewe.

## Uingizaji wa CSV
Tumia `docs/templates/mnyororo-kiolezo.csv`. Safu zinazohitajika: `taasisi`, `mradi`, `bajeti`. Zingine ni hiari (namba tupu = 0).
`uthibitisho_huru`: ndiyo/hapana. Mstari wenye `mstari` uleule husasishwa. Mistari mibaya inarukwa na kuorodheshwa.
Data ya CSV inatoka kwa taasisi: PAS haithibitishi usahihi wake. Ilinganishwe na GePG na NeST.

## Hatua zinazofuata
- [ ] Kuunganisha `malalamiko` na mfumo halisi wa malalamiko wa PAS kwa kitambulisho cha mradi.
- [ ] Kusoma data moja kwa moja kutoka GePG/NeST badala ya CSV.
- [ ] Kuhamisha hifadhi kutoka `localStorage` hadi backend (PostgreSQL) yenye kumbukumbu ya ukaguzi (hash-chain).
