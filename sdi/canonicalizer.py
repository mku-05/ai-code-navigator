from __future__ import annotations

import re
from dataclasses import dataclass

from .models import CanonicalEntity, EntityType


def slugify(value: str) -> str:
    text = re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")
    return text or "unknown"


@dataclass(frozen=True, slots=True)
class CatalogEntry:
    canonical_id: str
    surface: str
    entity_type: str
    aliases: tuple[str, ...] = ()


class EntityCatalog:
    def __init__(self) -> None:
        self._entries = self._build_entries()
        self._alias_map: dict[str, CatalogEntry] = {}
        for entry in self._entries:
            for alias in {entry.surface, *entry.aliases}:
                self._alias_map[alias.lower()] = entry

    def _build_entries(self) -> list[CatalogEntry]:
        return [
            CatalogEntry("CHEBI:6801", "metformin", EntityType.DRUG.value, ("glucophage", "metformin tablets")),
            CatalogEntry("CHEBI:15365", "aspirin", EntityType.DRUG.value, ("acetylsalicylic acid", "low-dose aspirin")),
            CatalogEntry("DRUG:sulfonylureas", "sulfonylureas", EntityType.DRUG.value, ("sulfonylurea",)),
            CatalogEntry("DRUG:statins", "statins", EntityType.DRUG.value, ("statin", "statin therapy")),
            CatalogEntry("DRUG:insulin", "insulin", EntityType.DRUG.value),
            CatalogEntry(
                "DRUG:sglt2_inhibitors",
                "SGLT2 inhibitors",
                EntityType.DRUG.value,
                ("sglt2 inhibitor", "sodium-glucose cotransporter-2 inhibitors"),
            ),
            CatalogEntry(
                "DRUG:glp1_ra",
                "GLP-1 receptor agonists",
                EntityType.DRUG.value,
                ("glp-1 ras", "glp-1 ra", "glp-1 receptor agonist"),
            ),
            CatalogEntry(
                "COND:type_2_diabetes",
                "type 2 diabetes",
                EntityType.CONDITION.value,
                ("type ii diabetes", "t2d", "t2dm", "type 2 diabetes mellitus"),
            ),
            CatalogEntry("COND:gestational_diabetes", "gestational diabetes mellitus", EntityType.CONDITION.value, ("gdm", "gestational diabetes")),
            CatalogEntry("COND:hyperglycemia", "hyperglycemia", EntityType.CONDITION.value, ("maternal hyperglycemia",)),
            CatalogEntry("COND:hypoglycemia", "hypoglycemia", EntityType.CONDITION.value, ("low blood sugar", "neonatal hypoglycemia")),
            CatalogEntry("COND:colorectal_cancer", "colorectal cancer", EntityType.CONDITION.value, ("colon cancer", "bowel cancer", "crc")),
            CatalogEntry("COND:cancer", "cancer", EntityType.CONDITION.value),
            CatalogEntry("COND:severe_renal_impairment", "severe renal impairment", EntityType.CONDITION.value, ("severe kidney failure",)),
            CatalogEntry("COND:moderate_kidney_impairment", "moderate kidney impairment", EntityType.CONDITION.value, ("moderate renal impairment",)),
            CatalogEntry("COND:cardiovascular_disease", "cardiovascular disease", EntityType.CONDITION.value, ("cv disease",)),
            CatalogEntry("COND:cardiovascular_mortality", "cardiovascular mortality", EntityType.CONDITION.value, ("cv mortality",)),
            CatalogEntry("COND:heart_failure", "heart failure", EntityType.CONDITION.value),
            CatalogEntry("MEASURE:egfr_below_30", "eGFR below 30", EntityType.MEASUREMENT.value, ("egfr < 30 ml/min", "egfr below 30 ml/min", "egfr falls below 30 ml/min")),
            CatalogEntry("CONCEPT:placebo", "placebo", EntityType.CONCEPT.value),
            CatalogEntry("CONCEPT:adults", "adults", EntityType.CONCEPT.value, ("adult", "average-risk adults")),
            CatalogEntry("CONCEPT:older_adults", "older adults", EntityType.CONCEPT.value, ("elderly adults",)),
            CatalogEntry("CONCEPT:hospital", "hospital", EntityType.CONCEPT.value),
            CatalogEntry("LOC:amsterdam", "Amsterdam", EntityType.LOCATION.value),
            CatalogEntry("CONCEPT:wheelchair_accessible", "wheelchair accessible", EntityType.CONCEPT.value),
            CatalogEntry("CONCEPT:public", "public", EntityType.CONCEPT.value),
        ]

    def lookup(self, surface: str, entity_type_hint: str | None = None) -> CanonicalEntity:
        cleaned = self._clean(surface)
        if not cleaned:
            cleaned = "unknown"
        entry = self._alias_map.get(cleaned.lower())
        if entry:
            return CanonicalEntity(
                canonical_id=entry.canonical_id,
                surface=entry.surface,
                type=entry.entity_type,
                aliases=list(entry.aliases),
            )
        entity_type = entity_type_hint or EntityType.UNKNOWN.value
        return CanonicalEntity(
            canonical_id=f"custom:{slugify(cleaned)}",
            surface=cleaned,
            type=entity_type,
            aliases=[],
        )

    def find_known_surfaces(self, text: str) -> list[str]:
        lowered = text.lower()
        matches = [entry.surface for entry in self._entries if entry.surface.lower() in lowered]
        return sorted(set(matches), key=len, reverse=True)

    @staticmethod
    def _clean(surface: str) -> str:
        text = surface.strip().strip(".?!,;:")
        text = re.sub(r"\s+", " ", text)
        text = re.sub(r"^(the|a|an) ", "", text, flags=re.IGNORECASE)
        return text.strip()
