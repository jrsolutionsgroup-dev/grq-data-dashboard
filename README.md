# GRQ Route Database

Een Streamlit-dashboard met een SQLite-database die wordt opgebouwd uit **jouw Excel-bestand**.
Er zit geen data in de app zelf: zonder upload is het dashboard leeg. Na het uploaden kun je alle
tabellen bekijken, doorzoeken, filteren, bewerken, met SQL bevragen en exporteren, en zie je de
Route Potential Score per voorgestelde route.

Vormgegeven in de huisstijl van de Hogeschool van Amsterdam (HvA-paars `#25167A`, lettertype
Open Sans), met lichte en donkere modus. By JR Aviation Solutions.

## Gebruik

1. Open de app en klik in de zijbalk op **Upload**. Kies je Excel-bestand (.xlsx).
2. Het bestand moet deze tabbladen hebben (hoofdletters en spaties maken niet uit):
   *Proposal Investigation, Airport Choice, Route Competitors, Surface Leakage,
   Weighted Connectivity, Estimated Loadfactors%*, en optioneel *Airports*.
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
samen 100% zijn (of schaalt ze daarnaar), en met **Terug naar bronwaarden** zet je alles terug.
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
4. OurAirports (public domain). https://ourairports.com/data/

**Coördinaten**: uit het optionele tabblad *Airports* in je Excel (kolommen *IATA*, *Latitude*,
*Longitude*, en optioneel *Country* (ISO-code, bijv. `ES`) en *Tax EUR*). Staat een luchthaven daar
niet in, dan gebruikt de app de ingebouwde lijst `assets/airports.csv` (OurAirports, public domain).

**Koppeling Weighted Connectivity**: dit tabblad heeft van zichzelf geen bestemmingskolom. Zet je
een kolom *Destination* in je Excel, dan wordt die gebruikt. Zo niet, dan hoort elk blok dat met
*AverageDay* begint bij het voorstel op dezelfde plek in Proposal Investigation.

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
| `assets/` | HvA-logo in wit en paars, en `airports.csv` met luchthavencoördinaten |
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
