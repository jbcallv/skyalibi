from dataclasses import dataclass


@dataclass(frozen=True)
class AirportSpec:
    iata: str
    iem_station: str
    timezone: str


TOP_60_AIRPORTS: tuple[AirportSpec, ...] = (
    AirportSpec("ATL", "ATL", "America/New_York"),
    AirportSpec("DFW", "DFW", "America/Chicago"),
    AirportSpec("DEN", "DEN", "America/Denver"),
    AirportSpec("ORD", "ORD", "America/Chicago"),
    AirportSpec("LAX", "LAX", "America/Los_Angeles"),
    AirportSpec("CLT", "CLT", "America/New_York"),
    AirportSpec("MCO", "MCO", "America/New_York"),
    AirportSpec("LAS", "LAS", "America/Los_Angeles"),
    AirportSpec("PHX", "PHX", "America/Phoenix"),
    AirportSpec("MIA", "MIA", "America/New_York"),
    AirportSpec("SEA", "SEA", "America/Los_Angeles"),
    AirportSpec("IAH", "IAH", "America/Chicago"),
    AirportSpec("JFK", "JFK", "America/New_York"),
    AirportSpec("EWR", "EWR", "America/New_York"),
    AirportSpec("SFO", "SFO", "America/Los_Angeles"),
    AirportSpec("BOS", "BOS", "America/New_York"),
    AirportSpec("MSP", "MSP", "America/Chicago"),
    AirportSpec("FLL", "FLL", "America/New_York"),
    AirportSpec("DTW", "DTW", "America/Detroit"),
    AirportSpec("LGA", "LGA", "America/New_York"),
    AirportSpec("PHL", "PHL", "America/New_York"),
    AirportSpec("SLC", "SLC", "America/Denver"),
    AirportSpec("DCA", "DCA", "America/New_York"),
    AirportSpec("SAN", "SAN", "America/Los_Angeles"),
    AirportSpec("BWI", "BWI", "America/New_York"),
    AirportSpec("TPA", "TPA", "America/New_York"),
    AirportSpec("AUS", "AUS", "America/Chicago"),
    AirportSpec("IAD", "IAD", "America/New_York"),
    AirportSpec("BNA", "BNA", "America/Chicago"),
    AirportSpec("MDW", "MDW", "America/Chicago"),
    AirportSpec("HNL", "PHNL", "Pacific/Honolulu"),
    AirportSpec("DAL", "DAL", "America/Chicago"),
    AirportSpec("PDX", "PDX", "America/Los_Angeles"),
    AirportSpec("STL", "STL", "America/Chicago"),
    AirportSpec("RDU", "RDU", "America/New_York"),
    AirportSpec("HOU", "HOU", "America/Chicago"),
    AirportSpec("SMF", "SMF", "America/Los_Angeles"),
    AirportSpec("MSY", "MSY", "America/Chicago"),
    AirportSpec("SJC", "SJC", "America/Los_Angeles"),
    AirportSpec("SJU", "TJSJ", "America/Puerto_Rico"),
    AirportSpec("SNA", "SNA", "America/Los_Angeles"),
    AirportSpec("MCI", "MCI", "America/Chicago"),
    AirportSpec("OAK", "OAK", "America/Los_Angeles"),
    AirportSpec("SAT", "SAT", "America/Chicago"),
    AirportSpec("RSW", "RSW", "America/New_York"),
    AirportSpec("IND", "IND", "America/Indiana/Indianapolis"),
    AirportSpec("CLE", "CLE", "America/New_York"),
    AirportSpec("PIT", "PIT", "America/New_York"),
    AirportSpec("CVG", "CVG", "America/New_York"),
    AirportSpec("CMH", "CMH", "America/New_York"),
    AirportSpec("OGG", "PHOG", "Pacific/Honolulu"),
    AirportSpec("PBI", "PBI", "America/New_York"),
    AirportSpec("JAX", "JAX", "America/New_York"),
    AirportSpec("ONT", "ONT", "America/Los_Angeles"),
    AirportSpec("BDL", "BDL", "America/New_York"),
    AirportSpec("CHS", "CHS", "America/New_York"),
    AirportSpec("ANC", "PANC", "America/Anchorage"),
    AirportSpec("BUR", "BUR", "America/Los_Angeles"),
    AirportSpec("MKE", "MKE", "America/Chicago"),
    AirportSpec("OMA", "OMA", "America/Chicago"),
)

AIRPORT_BY_IATA: dict[str, AirportSpec] = {spec.iata: spec for spec in TOP_60_AIRPORTS}
TOP_60_IATA_SET: frozenset[str] = frozenset(AIRPORT_BY_IATA.keys())

CARRIER_NAMES: dict[str, str] = {
    "AA": "American",
    "AS": "Alaska",
    "B6": "JetBlue",
    "DL": "Delta",
    "F9": "Frontier",
    "G4": "Allegiant",
    "HA": "Hawaiian",
    "NK": "Spirit",
    "UA": "United",
    "WN": "Southwest",
}

FORTRESS_HUBS: dict[str, frozenset[str]] = {
    "AA": frozenset({"DFW", "CLT", "MIA", "PHL", "PHX", "DCA", "ORD"}),
    "DL": frozenset({"ATL", "DTW", "MSP", "SLC", "SEA", "JFK", "BOS"}),
    "UA": frozenset({"ORD", "DEN", "IAH", "EWR", "SFO", "IAD", "LAX"}),
    "WN": frozenset({"DAL", "MDW", "HOU", "BWI", "DEN", "LAS", "PHX", "BNA"}),
    "AS": frozenset({"SEA", "PDX", "ANC", "SFO"}),
    "B6": frozenset({"JFK", "BOS", "FLL", "MCO"}),
    "NK": frozenset({"FLL", "MCO", "LAS"}),
    "F9": frozenset({"DEN", "MCO", "LAS"}),
    "G4": frozenset({"LAS", "MCO"}),
    "HA": frozenset({"HNL", "OGG"}),
}
