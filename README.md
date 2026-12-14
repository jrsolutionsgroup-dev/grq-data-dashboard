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
`scoring.py`; gewichten, belastingtarieven en de ideale afstand staan bovenaan dat bestand.

**Business:** `Score = 0.45 × Demand + 0.35 × Connectivity + 0.20 × Market Headroom`

**Non-business:** `Score = 0.45 × Demand + 0.20 × Market Headroom + 0.15 × Vliegbelasting + 0.20 × Afstand`

- **Catchment Demand**: som van *PAX from catchment* (Route Competitors) voor alle routings naar de
  bestemming, genormaliseerd t.o.v. het hoogste voorstel (= 100).
- **Transfer Connectivity** (alleen business): gemiddelde *Transfer Potential* over Mo–Su (zonder
  *AverageDay*) in Weighted Connectivity, voor de voorgestelde carrier(s) op die bestemming.
- **Market Headroom**: `min((100% − Max Choice Prob) × 2.5, 100)`, met de hoogste kans uit Airport
  Choice voor routes naar de bestemming, voor het PAX-type van het voorstel.
- **Vliegbelasting** (alleen non-business): Nederlandse vliegbelasting 2027 per vertrekkende
  passagier: € 31,04 (tot 2.000 km), € 49,87 (2.000–5.500 km), € 59,43 (verder).
  € 31,04 = 100 punten, € 59,43 = 0 punten. EU-bestemmingen vallen wettelijk altijd in het lage
  tarief; voor andere landen bepaalt de berekende afstand de klasse. Een eigen tarief in het
  tabblad *Airports* (kolom *Tax EUR*) gaat voor.
- **Afstand** (alleen non-business): hemelsbrede afstand tussen vertrek- en aankomstluchthaven.
  1.500–3.500 km = 100 punten; daarbuiten lineair aflopend tot 0 punten bij 500 km en 7.000 km.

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
