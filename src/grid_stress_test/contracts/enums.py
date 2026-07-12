"""Closed vocabularies used by canonical project tables."""

from enum import StrEnum


class AssumptionClass(StrEnum):
    OFFICIAL = "official"
    OBSERVED = "observed"
    DERIVED = "derived"
    SENSITIVITY_ONLY = "sensitivity_only"


class CapacityMeasure(StrEnum):
    NAMEPLATE = "nameplate_mw"
    SUMMER_CAPABILITY = "summer_capability_mw"
    WINTER_CAPABILITY = "winter_capability_mw"
    ACCREDITED = "accredited_capacity_mw"
    FIRM = "firm_capacity_mw"


class GeneratorStatus(StrEnum):
    OPERATING = "operating"
    OUT_OF_SERVICE = "out_of_service"
    STANDBY = "standby"
    PROPOSED = "proposed"
    CANCELED = "canceled"
    RETIRED = "retired"
    UNKNOWN = "unknown"


class PjmMembership(StrEnum):
    INCLUDED = "included"
    EXCLUDED = "excluded"
    UNRESOLVED = "unresolved"


class Technology(StrEnum):
    BATTERY_STORAGE = "battery_storage"
    BIOMASS = "biomass"
    COAL = "coal"
    GEOTHERMAL = "geothermal"
    HYDRO = "hydro"
    NATURAL_GAS = "natural_gas"
    NUCLEAR = "nuclear"
    OIL = "oil"
    OTHER = "other"
    SOLAR = "solar"
    WIND = "wind"
