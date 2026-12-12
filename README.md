# GRQ Route Database

Een Python-database (SQLite) met een Streamlit-webapp, gebouwd uit `test-grq.xlsx`.
In de app kun je alle tabellen bekijken, doorzoeken, filteren, bewerken, met SQL bevragen
en exporteren naar Excel of CSV. Vormgegeven in de huisstijl van de Hogeschool van Amsterdam
(HvA-paars `#25167A`, lettertype Open Sans), by JR Aviation Solutions.
Met lichte en donkere modus: standaard volgt de app je apparaat; wisselen kan via ⋮ rechtsboven › Settings › Theme. Kleuren staan in `.streamlit/config.toml`.

## Route Potential Score (0 – 100)

`Score = 0.45 × Demand + 0.35 × Connectivity + 0.20 × Market Headroom`, per voorstel uit
Proposal Investigation. De berekening staat in `scoring.py`; de gewichten staan bovenaan dat bestand.

- **Catchment Demand (45%)**: som van *PAX from catchment* (Route Competitors) voor alle routings
  naar de bestemming, genormaliseerd t.o.v. het hoogste voorstel (= 100).
- **Transfer Connectivity (35%)**: gemiddelde *Transfer Potential* over Mo–Su (zonder *AverageDay*)
  in Weighted Connectivity, voor de voorgestelde carrier(s) op die bestemming.
- **Market Headroom (20%)**: `min((100% − Max Choice Prob) × 2.5, 100)`, met de hoogste kans uit
  Airport Choice voor routes naar de bestemming, voor het PAX-type van het voorstel.

**Koppeling Weighted Connectivity**: het originele tabblad heeft geen bestemmingskolom. De app
voegt een kolom *Destination* toe. Zet je die kolom zelf in je Excel, dan wordt die gebruikt.
Zo niet, dan hoort elk blok dat met *AverageDay* begint bij het voorstel op dezelfde plek in
Proposal Investigation (in de testdata: SAS ATR → CPH, TRA 73H → AGP, TRA A21N → ALC).

Uitkomst met de testdata: AGP 85,6 · ALC 69,5 · CPH 51,2.

## Eigen Excel uploaden

In de zijbalk staat **Upload je eigen Excel-bestand**. Na het uploaden werkt de hele app met jouw
bestand. Elke gebruiker ziet alleen zijn eigen upload, dus de standaarddata wordt niet overschreven.
Met **Terug naar standaarddata** ga je terug.

- Je bestand moet dezelfde tabbladen en kolomkoppen hebben als het voorbeeld. Download dat via
  **Download voorbeeld-Excel** in de zijbalk. Hoofdletters en spaties maken niet uit.
- Ontbreekt een tabblad of kolom, dan meldt de app dat en blijft dat onderdeel leeg.
- Een bestand dat je via **Export** downloadt, kun je later weer uploaden.

## Inhoud

| Bestand | Wat het doet |
|---|---|
| `app.py` | De Streamlit-app |
| `scoring.py` | Berekening van de Route Potential Score |
| `schema.py` | Beschrijving van de tabellen en kolommen |
| `db.py` | Lezen en schrijven van de database |
| `build_db.py` | Bouwt `data/grq.db` opnieuw op uit het Excel-bestand |
| `data/grq.db` | De SQLite-database |
| `data/test-grq.xlsx` | Het originele Excel-bestand (ook het voorbeeld in de app) |
| `assets/` | HvA-logo in wit en paars |
| `.streamlit/config.toml` | Kleuren en lettertype (huisstijl) |

Tabellen in de database: `proposal_investigation`, `airport_choice`, `route_competitors`,
`surface_leakage`, `weighted_connectivity`, `estimated_loadfactors`.
(Het tabblad *Concrete Proposal Setup* was leeg en is niet opgenomen.)

## Lokaal draaien

```bash
pip install -r requirements.txt
streamlit run app.py
```

De app opent op http://localhost:8501.

## Op GitHub zetten

1. Maak een nieuwe repository op https://github.com/new (bijv. `grq-database`).
2. Upload alle bestanden uit deze map, ook de mappen `data/`, `assets/` en `.streamlit/`.
   Let op: `.streamlit` is een verborgen map. Zonder die map werkt de app wel, maar zonder HvA-kleuren.
   Via de website: *Add file > Upload files*. Of via de terminal:

```bash
git init
git add .
git commit -m "GRQ database"
git branch -M main
git remote add origin https://github.com/JOUW-NAAM/grq-database.git
git push -u origin main
```

## Online zetten op Streamlit Community Cloud (gratis)

1. Ga naar https://share.streamlit.io en log in met je GitHub-account.
2. Klik op **Create app** en kies je repository, branch `main` en bestand `app.py`.
3. Klik op **Deploy**. Na een minuut of twee staat de app online.

### Wachtwoord voor bewerken (optioneel, aangeraden)

Zonder wachtwoord kan iedereen met de link gegevens wijzigen. Stel er een in via
**App settings > Secrets** in Streamlit Cloud:

```toml
edit_password = "kies-een-wachtwoord"
```

Bekijken en een eigen Excel uploaden blijft voor iedereen mogelijk; de standaarddata bewerken alleen met het wachtwoord.
Lokaal kan hetzelfde in `.streamlit/secrets.toml` (zie `secrets.toml.example`).
Wil je de app helemaal afschermen, zet de repository dan op privé en deel de app
alleen met bepaalde e-mailadressen (Streamlit Cloud > Share).

## Belangrijk: wijzigingen bewaren

Streamlit Community Cloud bewaart wijzigingen in de database **niet blijvend**: na een herstart
of nieuwe deploy staat weer de versie uit GitHub online. Zo bewaar je wijzigingen:

1. Ga in de app naar **Export** en klik **Download database (grq.db)**.
2. Vervang `data/grq.db` in je GitHub-repository door het gedownloade bestand.

Of vervang `data/test-grq.xlsx` in GitHub door je nieuwe Excel, draai `python build_db.py` en zet de nieuwe `grq.db` in GitHub.

Voor een database die wijzigingen direct blijvend bewaart, kun je later overstappen op een
online database (bijv. Supabase of Neon, met een gratis laag); alleen `db.py` hoeft dan te veranderen.

## Opgeschoonde gegevens

Bij het omzetten is het volgende aangepast of opgevallen:

- **Airport Choice**: de kansen voor de CPH-routes stonden als `87633`, `8845`, `3521`
  in plaats van `87,633`, `8,845`, `3,521` (punt als duizendtal). Ze zijn gedeeld door 1000;
  opgeteld komen ze nu op 100%.
- **Route Competitors**: de laatste twee rijen hebben geen routing; één bevat alleen de
  share-percentages. Ze zijn bewaard zodat je zelf kunt beslissen (verwijderen kan in de app).
- **Surface Leakage**: AYT heeft een leakage van `3.463` terwijl de andere waarden hele getallen
  zijn. Mogelijk is dit `3463`; dit is niet aangepast.
- Tijden zijn opgeslagen als tekst `HH:MM`, en kolomnamen zijn omgezet naar
  `kleine_letters_met_underscores` (typfouten als *Propsal* en *Travelime* zijn rechtgezet).
