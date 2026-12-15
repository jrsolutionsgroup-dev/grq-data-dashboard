# GRQ Route Database

Een Streamlit-dashboard met een SQLite-database die wordt opgebouwd uit **jouw Excel-bestand**.
Er zit geen data in de app zelf: zonder upload is het dashboard leeg. Na het uploaden kun je alle
tabellen bekijken, doorzoeken, filteren, bewerken, met SQL bevragen en exporteren, en zie je de
Route Potential Score per voorgestelde route.

Vormgegeven in de huisstijl van de Hogeschool van Amsterdam (HvA-paars `#25167A`, lettertype
Open Sans), met lichte en donkere modus. By JR Aviation Solutions.

## Taal: Nederlands en Engels

Bovenaan de zijbalk kies je **NL** of **EN**. Alle teksten, tabellen, oordelen, toelichtingen en de
Excel-export volgen die keuze, en getallen worden per taal opgemaakt (1.234,5 of 1,234.5).
Standaard volgt de app de taal van je browser. Met `?lang=en` of `?lang=nl` achter de link open je
de app direct in een taal, handig om te delen. De teksten staan als Nederlands–Engels-paren in de
code (`L("…", "…")`, zie `i18n.py`).

## Gebruik

1. Open de app en klik in de zijbalk op **Upload**. Kies je Excel-bestand (.xlsx).
2. Het bestand moet deze tabbladen hebben (hoofdletters en spaties maken niet uit):
   *Proposal Investigation, Airport Choice, Route Competitors, Surface Leakage,
   Weighted Connectivity, Estimated Loadfactors%*, en optioneel *Airports*, *Air Passenger Tax*, *EU Countries*, *Metro Areas*, *Schiphol Leakage* en *Historic GRQ*.
   Download **Leeg sjabloon** in de zijbalk voor de juiste kolomkoppen.
3. Ontbreekt een tabblad of kolom, dan meldt de app dat en blijft dat onderdeel leeg.

Je gegevens staan alleen in jouw sessie. Andere gebruikers zien ze niet. Verwijder je het
bestand uit de uploader of sluit je het tabblad, dan is alles weer leeg. Wil je wijzigingen
bewaren, download dan via **Export** een Excel-bestand. Dat kun je later weer uploaden.

Licht of donker kies je via het menu **⋮ rechtsboven › Settings › Theme**. Standaard volgt de app
de instelling van je apparaat.

## Route Potential Score (0 – 100)

De formule hangt af van het **PAX Type** in Proposal Investigation. De berekening staat in
`scoring.py`. Bovenaan dat bestand staan ook de bronnen en de afleiding van elk getal.

**Business:** `Score = 0,431 × Demand + 0,397 × Connectivity + 0,172 × Market Headroom`

**Non-business:** `Score = 0,303 × Demand + 0,121 × Market Headroom + 0,155 × Vliegbelasting + 0,421 × Afstand`

### Waar de gewichten vandaan komen

De gewichten zijn afgeleid uit Koma e.a. (2025): een AHP-analyse waarin negen experts van Turkish
Airlines criteria voor nieuwe routes paarsgewijs vergeleken. De criteria die bij elk onderdeel horen
zijn opgeteld en daarna geschaald naar 100%:

| Onderdeel | Criteria in de bron | Gewicht in bron | Business | Non-business |
|---|---|---|---|---|
| Demand | bevolking, inkomen, toerisme, economy- en business-passagiers | 22,6% | 43,1% | 30,3% |
| Connectivity | overstappende passagiers | 20,8% | 39,7% | – |
| Headroom | ticketprijs, aantal en frequentie concurrenten | 9,0% | 17,2% | 12,1% |
| Vliegbelasting | routekosten | 11,6% | – | 15,5% |
| Afstand | afstand × brandstof | 31,4% | – | 42,1% |
| **Deler** | | | **52,4** | **74,6** |

Kanttekeningen: de bron gaat over een netwerkmaatschappij met een hub, waar overstappers zwaarder
wegen dan op een regionale luchthaven. Afstand is in de bron een kostenpost (korter is goedkoper);
in dit model geldt een ideale bandbreedte.

### Onderdelen

- **Catchment Demand**: som van *PAX from catchment* (Route Competitors) voor alle routings naar de
  bestemming, genormaliseerd t.o.v. het hoogste voorstel (= 100).
- **Transfer Connectivity** (alleen business): gemiddelde *Transfer Potential* over Mo–Su (zonder
  *AverageDay*) in Weighted Connectivity, voor de voorgestelde carrier(s) op die bestemming.
- **Market Headroom**: `min((100% − Max Choice Prob) × 2.5, 100)`. De factor 2,5 komt uit de
  oorspronkelijke opdracht.
- **Vliegbelasting** (alleen non-business): tarieven 2027 volgens Ondernemersplein: € 31,04
  (tot 2.000 km), € 49,87 (2.000–5.500 km), € 59,43 (verder). € 31,04 = 100 punten, € 59,43 = 0.
  EU-bestemmingen vallen wettelijk altijd in het lage tarief.
- **Afstand** (alleen non-business): hemelsbrede afstand vertrek–aankomst. 1.500–3.500 km = 100
  punten, lineair aflopend tot 0 bij 500 en 7.000 km. Dit is een eigen aanname.

### Instellingen

Op de pagina **Instellingen** in de app kun je alle getallen aanpassen: de gewichten, de
headroom-factor, de belastingtarieven en de afstandsgrenzen. De app controleert of de gewichten
samen 100% zijn. Is dat niet zo, dan kun je toch opslaan, maar krijg je op de pagina's Overzicht,
Route Potential Score en Instellingen een melding dat de uitkomst kan afwijken van een realistische
score. Met **Opslaan en schalen naar 100%** rekent de app de gewichten om, en met **Terug naar
bronwaarden** zet je alles terug.
Wijzigingen gelden alleen in jouw sessie. De Excel-export bevat een tabblad *Instellingen score* met
de gebruikte waarden en hun bron.

### Bronnen

1. Koma, Ş., Kuşakcı, A. O., & Haji Amiri, M. (2025). A hybridized Pythagorean fuzzy AHP and WASPAS
   method for airline new route selection: Case study of Turkish Airline. *Journal of Modelling in
   Management*. https://doi.org/10.1108/JM2-07-2024-0222 (open access:
   https://hdl.handle.net/20.500.12154/3206)
2. Athab, M. (2024). *Airline new route selection with Pythagorean fuzzy AHP and MOORA methods: An
   application for an airline* [Masterscriptie, Ibn Haldun University]. Ter controle.
3. Ondernemersplein (Rijksoverheid). Hoge tarief vliegbelasting stijgt minder hard.
   https://ondernemersplein.overheid.nl/wetswijzigingen/hoge-tarief-vliegbelasting-stijgt-minder-hard/

## Referentiedata: alleen uit de Excel

De app bevat **zelf geen gegevens**. Ook referentiedata komt uit tabbladen in je Excel, elk met een
kolom *Source* waarin de bron van de waarde staat:

| Tabblad | Kolommen | Waarvoor |
|---|---|---|
| **Airports** | IATA, Name, City, Country, Latitude, Longitude, Tax EUR (optioneel), Source | Afstand, belastingtarief en koppeling van de Schiphol-leakage |
| **Air Passenger Tax** | Band, Up to km (leeg = geen bovengrens), Rate EUR, Year, Source | Tarieven en afstandsklassen van de vliegbelasting |
| **EU Countries** | Country (ISO-2), Name, Source | Landen die altijd in het laagste tarief vallen |
| **Metro Areas** | Code, City, Source | Stadsgebieden in het leakage-bestand (bijv. LON = London) |

Ontbreekt een tabblad of een luchthaven, dan berekent de app dat onderdeel niet (het telt als 0
punten) en meldt hij welk tabblad of welke luchthaven ontbreekt. Voeg je een nieuwe bestemming toe aan
Proposal Investigation, zet die luchthaven dan ook in *Airports*.

De instellingen (gewichten, headroom-factor, afstandsgrenzen en drempels) hebben wel standaardwaarden
in de code; die pas je aan op de pagina **Instellingen**.

**Koppeling Weighted Connectivity**: dit tabblad heeft van zichzelf geen bestemmingskolom. Zet je
een kolom *Destination* in je Excel, dan wordt die gebruikt. Zo niet, dan hoort elk blok dat met
*AverageDay* begint bij het voorstel op dezelfde plek in Proposal Investigation.

## Haalbaarheid

De pagina **Haalbaarheid** brengt per route alle gegevens uit het dashboard samen en geeft een
concreet oordeel: **Feasible**, **Voorwaardelijk** of **Niet feasible**. De regels staan in
`feasibility.py`.

| Toets | ✅ ok | ⚠️ let op | ❌ niet ok |
|---|---|---|---|
| Bezettingsgraad (SLF, MKmetric) | ≥ 75% (of > 100%) | 60–75% | < 60% |
| Route Potential Score | ≥ 70 | 50–70 | < 50 |
| Marktruimte (Headroom) | ≥ 40 | < 40 | – |
| Historische toets (voorspelling / piek GRQ) | 50–150% | daarbuiten | – |
| Schiphol-markt (leakage-trend) | groeit | krimpt | – |

- **Niet feasible:** bezettingsgraad of score is ❌.
- **Feasible:** bezettingsgraad en score zijn ✅ en geen toets is ⚠️ of ❌.
- **Voorwaardelijk:** alle andere gevallen. Toetsen zonder gegevens (➖) tellen niet mee.

**Kanttekening:** de bezettingsgraad komt uit MKmetric en is een modeluitkomst; de werkelijkheid kan
sterk afwijken. Daarom toont de pagina per route ook de **minimale bezettingsgraad**: vanaf welke
SLF de route *voorwaardelijk* (60%) en *feasible* (75%) is, omgerekend naar passagiers, met het
verschil t.o.v. de voorspelling (buffer of tekort). Feasible is alleen via de bezettingsgraad te
bereiken als de andere toetsen in orde zijn; anders noemt de app welke toetsen eerst opgelost moeten
worden. Heeft de bestemming een **historische load factor** (tabblad Historic GRQ), dan staat die in
een apart heads-up-blok, met het gemiddelde, de spreiding en de vergelijking met de voorspelling.

Per route rekent de app ook uit wat nodig is om 75% bezetting te halen: het aantal vluchten met het
huidige toestel, of het aantal stoelen per vlucht bij de huidige frequentie. De drempels zijn eigen
aannames en aan te passen in **Instellingen**. Het oordeel staat ook in de Excel-export.

## Schiphol Leakage

De pagina **Schiphol Leakage** toont hoeveel passagiers uit de GRQ-catchment via Schiphol naar de
voorgestelde bestemmingen vliegen (Schiphol Continu Onderzoek, True OD, one-way). Per bestemming en
per jaar staan Total, Business en Leisure, letterlijk uit het leakage-bestand. De leakage telt
niet mee in de Route Potential Score.

- **Alleen bestemmingen uit Proposal Investigation** worden meegenomen.
- **De bestemming komt uit de eerste kolom** (*Airport of destination*) van elk tabblad `GRQ <jaar>`.
  In 2025 staat daar een code (`AGP-Malaga`), in eerdere jaren een naam (`Copenhagen/Kastrup`).
  De app koppelt die namen aan de IATA-code via de luchthavenlijst en de *City* uit Proposal Investigation.
- **Business/Leisure:** 2019 en 2022 = NL + non-NL; 2023 = kolommen *Business*/*Leisure*;
  2024 en 2025 = *Business (ow)*/*Leisure (ow)*.
- **Steden met meerdere luchthavens (bijv. London):** standaard telt alleen de luchthaven zelf
  (bijv. *London/Heathrow*). Met de schakelaar **Stadsgebied meenemen** gebruikt de app het hele
  gebied (*London/all airports* of *LON-All airports*). Heeft een jaar daar geen rij voor (2019, 2022),
  dan is het gebied berekend als som van de losse luchthavens; dat staat in de kolom *Note*.

**Twee manieren om de leakage in te lezen:**
1. **Tabblad *Schiphol Leakage* in je test-Excel.** Maak dat tabblad met
   `python leakage.py test.xlsx leakage.xlsx uitvoer.xlsx`.
2. **Het leakage-bestand apart uploaden** via *Schiphol leakage-Excel (optioneel)* in de zijbalk.
   Dat vervangt het tabblad uit je test-Excel zolang het bestand in de uploader staat.

**Let op:** de leakage-data is volgens het bestand *alleen voor intern gebruik*. Zet het
leakage-bestand en een test-Excel met het tabblad *Schiphol Leakage* niet in een openbare
GitHub-repository.

## Historische vergelijking

De pagina **Historische vergelijking** legt de voorspelling van MKmetric (tabblad *Estimated
Loadfactors*: All pax, Local pax, SLF, vluchten) naast de werkelijke passagiersaantallen van GRQ op
dezelfde bestemming. Alleen bestemmingen uit Proposal Investigation worden meegenomen.

- Per bestemming: de voorspelling, de historische piek (met jaar), het gemiddelde, het laatste jaar
  t/m 2019 (vóór COVID), de piek *ex transit*, en de meest recente Schiphol-leakage.
- Grafiek: historische passagiers per jaar (lijn) met de voorspelling als stippellijn.
- Let op: historisch is *Pax incl. transit* (alle richtingen), de voorspelling is MKmetric *All pax*.
  Transit (aan boord blijven bij een tussenstop) is iets anders dan transfer (overstappen).
  De historische cijfers horen bij een andere maatschappij, een ander toestel en een andere frequentie.

Het bronbestand bestaat uit blokken met een titel met IATA-code (*Malaga (AGP)* of *Antalya - AYT*),
een kopregel (*Jaar*, *Pax*, …) en per jaar een rij. `historic.py` leest dat in, ook blokken
zonder eigen kopregel. Maandtabellen worden overgeslagen.

**Twee manieren om de historische data in te lezen:**
1. **Tabblad *Historic GRQ* in je test-Excel.** Maak dat met
   `python historic.py test.xlsx historisch.xlsx uitvoer.xlsx`.
2. **Het historische bestand apart uploaden** via *Historische GRQ-data (optioneel)* in de zijbalk.

## Losse bestanden uploaden

In de zijbalk staan naast de hoofd-upload twee optionele uploadknoppen: *Schiphol leakage-Excel*
en *Historische GRQ-data*. Een los geüpload bestand gaat voor op het tabblad in je test-Excel,
zolang het in de uploader staat. Haal je het weg, dan gebruikt de app weer het tabblad uit je
test-Excel (of niets, als dat tabblad er niet is). Upload eerst je test-Excel: de losse bestanden
worden gefilterd op de bestemmingen uit Proposal Investigation.

## Wat er bij het inlezen gebeurt

- Kolomnamen worden omgezet naar `kleine_letters_met_underscores`.
- Tijden worden opgeslagen als tekst `HH:MM`.
- In *Airport Choice* worden kansen boven 100 gedeeld door 1000. Die zijn met een punt als
  duizendtal ingevoerd, bijvoorbeeld `87633` → `87,633`.

## Bestanden

| Bestand | Wat het doet |
|---|---|
| `app.py` | De Streamlit-app |
| `scoring.py` | Berekening van de Route Potential Score |
| `schema.py` | Beschrijving van de tabbladen en kolommen |
| `build_db.py` | Zet een Excel-bestand om naar een SQLite-database |
| `db.py` | Lezen en schrijven van de database |
| `leakage.py` | Inlezen van de Schiphol-leakage en aanvullen van test.xlsx |
| `historic.py` | Inlezen van de historische GRQ-data en aanvullen van test.xlsx |
| `feasibility.py` | Haalbaarheidsoordeel per route |
| `i18n.py` | Taalkeuze (Nederlands/Engels) en getalnotatie |
| `assets/` | `hva-logo.svg` (logo, kleurt mee met licht/donker), `favicon.svg` (paars bij een lichte, wit bij een donkere browser) |
| `.streamlit/config.toml` | Kleuren en lettertype, licht en donker |

## Lokaal draaien

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Online zetten

1. Zet alle bestanden in een GitHub-repository, ook de mappen `assets/` en `.streamlit/`.
2. Ga naar https://share.streamlit.io, klik **Create app** en kies je repository, branch `main` en
   main file path `app.py`.
3. Klik **Deploy**.
