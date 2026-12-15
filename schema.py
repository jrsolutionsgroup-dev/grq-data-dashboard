"""
Beschrijving van alle tabellen in de database.

Per tabel: welk Excel-tabblad de bron is, de tabelnaam in SQLite en de kolommen.
Elke kolom is (naam in Excel, kolomnaam in database, label in de app, type).
Type is "text", "int", "real" of "time" (tijd wordt opgeslagen als "HH:MM").
"""

TABLES = {
    "proposal_investigation": {
        "sheet": "Proposal Investigation",
        "title": "Proposal Investigation",
        "columns": [
            ("Departure", "departure", "Departure", "text"),
            ("Arrival", "arrival", "Arrival", "text"),
            ("City", "city", "City", "text"),
            ("PAX Type", "pax_type", "PAX Type", "text"),
            ("ACFT Propsal", "acft_proposal", "ACFT Proposal", "text"),
            ("Airline ICAO Propsal", "airline_icao_proposal", "Airline ICAO Proposal", "text"),
        ],
    },
    "airport_choice": {
        "sheet": "Airport Choice",
        "title": "Airport Choice",
        "columns": [
            ("Route", "route", "Route", "text"),
            ("Probability% Business", "probability_business", "Probability % Business", "real"),
            ("Probability% Non-Business", "probability_non_business", "Probability % Non-Business", "real"),
            ("Origin Zone", "origin_zone", "Origin Zone", "text"),
            ("Trip Purpose", "trip_purpose", "Trip Purpose", "text"),
        ],
    },
    "route_competitors": {
        "sheet": "Route Competitors",
        "title": "Route Competitors",
        "columns": [
            ("Invest Original", "invest_original", "Invest Original", "text"),
            ("Routing", "routing", "Routing", "text"),
            ("Operating Days per Week", "operating_days_per_week", "Operating Days / Week", "int"),
            ("Frequency per Week", "frequency_per_week", "Frequency / Week", "int"),
            ("Average Distance (KM)", "average_distance_km", "Avg Distance (km)", "int"),
            ("Travelime (HH:MM)", "travel_time", "Travel Time (HH:MM)", "time"),
            ("PAX from catchment", "pax_from_catchment", "PAX from Catchment", "int"),
            ("Share % Business", "share_business", "Share % Business", "real"),
            ("Share % Non-business", "share_non_business", "Share % Non-Business", "real"),
            ("Catchment", "catchment", "Catchment", "text"),
        ],
    },
    "surface_leakage": {
        "sheet": "Surface Leakage",
        "title": "Surface Leakage",
        "columns": [
            ("Airport", "airport", "Airport", "text"),
            ("Destination", "destination", "Destination", "text"),
            ("Catchment ID", "catchment_id", "Catchment ID", "text"),
            ("Region", "region", "Region", "text"),
            ("PAX from catchment", "pax_from_catchment", "PAX from Catchment", "int"),
            ("Pax leakage", "pax_leakage", "PAX Leakage", "real"),
        ],
    },
    "weighted_connectivity": {
        "sheet": "Weighted Connectivity",
        "title": "Weighted Connectivity",
        "columns": [
            ("Destination", "destination", "Destination", "text"),
            ("Day outbound", "day_outbound", "Day Outbound", "text"),
            ("Departure GRQ", "departure_grq", "Departure GRQ", "time"),
            ("Arrival Dest", "arrival_dest", "Arrival Dest", "time"),
            ("Block Time Outbound", "block_time_outbound", "Block Time Outbound", "text"),
            ("TZ GRQ", "tz_grq", "TZ GRQ (min)", "int"),
            ("Day inbound", "day_inbound", "Day Inbound", "text"),
            ("Departure Dest", "departure_dest", "Departure Dest", "time"),
            ("Arrival GRQ", "arrival_grq", "Arrival GRQ", "time"),
            ("Block Time Inbound", "block_time_inbound", "Block Time Inbound", "text"),
            ("TZ Dest", "tz_dest", "TZ Dest (min)", "int"),
            ("Transfer Potential", "transfer_potential", "Transfer Potential", "real"),
            ("Fleet", "fleet", "Fleet", "text"),
            ("Airline", "airline", "Airline", "text"),
        ],
    },
    "estimated_loadfactors": {
        "sheet": "Estimated Loadfactors%",
        "title": "Estimated Loadfactors",
        "columns": [
            ("Route", "route", "Route", "text"),
            ("Airline", "airline", "Airline", "text"),
            ("Aircrafts", "aircrafts", "Aircraft", "text"),
            ("All pax", "all_pax", "All PAX", "int"),
            ("Local pax", "local_pax", "Local PAX", "int"),
            ("Transfer pax", "transfer_pax", "Transfer PAX", "int"),
            ("Pax / flight", "pax_per_flight", "PAX / Flight", "int"),
            ("Flights", "flights", "Flights", "int"),
            ("Capacity", "capacity", "Capacity", "int"),
            ("SLF %", "slf_pct", "SLF %", "real"),
        ],
    },
    # Optioneel tabblad: eigen coördinaten (gaan voor de ingebouwde luchthavenlijst)
    # en eventueel een eigen vliegbelastingtarief per luchthaven.
    "airports": {
        "sheet": "Airports",
        "title": "Airports (optioneel)",
        "optional": True,
        "columns": [
            ("IATA", "iata", "IATA", "text"),
            ("Latitude", "latitude", "Latitude", "real"),
            ("Longitude", "longitude", "Longitude", "real"),
            ("Country", "country", "Country (ISO-2)", "text"),
            ("Tax EUR", "tax_eur", "Vliegbelasting (EUR)", "real"),
        ],
    },
    # Optioneel tabblad: Schiphol-leakage voor de bestemmingen uit Proposal Investigation.
    # Wordt gevuld door leakage.py (of door het leakage-bestand in de app te uploaden).
    "schiphol_leakage": {
        "sheet": "Schiphol Leakage",
        "title": "Schiphol Leakage (optioneel)",
        "optional": True,
        "columns": [
            ("Destination", "destination", "Destination", "text"),
            ("Year", "year", "Year", "int"),
            ("Airport of destination", "airport_of_destination", "Airport of destination", "text"),
            ("Type", "type", "Type", "text"),
            ("Total (OW)", "total_ow", "Total (OW)", "real"),
            ("Business (OW)", "business_ow", "Business (OW)", "real"),
            ("Leisure (OW)", "leisure_ow", "Leisure (OW)", "real"),
            ("Note", "note", "Note", "text"),
        ],
    },
    # Optioneel tabblad: historische passagiersdata GRQ voor de bestemmingen uit Proposal Investigation.
    # Wordt gevuld door historic.py (of door het historische bestand in de app te uploaden).
    "historic_grq": {
        "sheet": "Historic GRQ",
        "title": "Historic GRQ (optioneel)",
        "optional": True,
        "columns": [
            ("Destination", "destination", "Destination", "text"),
            ("Year", "year", "Year", "int"),
            ("Name", "name", "Name", "text"),
            ("Pax incl. transit", "pax", "Pax incl. transit", "real"),
            ("Pax ex transit", "pax_ex_transit", "Pax ex transit", "real"),
            ("Transit", "transit", "Transit", "real"),
            ("Flights", "flights", "Flights", "real"),
            ("Load factor", "load_factor", "Load factor", "real"),
            ("Sheet", "sheet", "Sheet", "text"),
        ],
    },
}

SQL_TYPES = {"text": "TEXT", "int": "INTEGER", "real": "REAL", "time": "TEXT"}


def labels(table: str) -> dict:
    """Kolomnaam in database -> label in de app."""
    return {c[1]: c[2] for c in TABLES[table]["columns"]}


def col_types(table: str) -> dict:
    return {c[1]: c[3] for c in TABLES[table]["columns"]}
