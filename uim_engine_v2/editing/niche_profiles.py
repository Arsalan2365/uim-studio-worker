"""Niche profiles for all seven UniverseInMinute Studio channel niches."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class NicheProfile:
    niche_id: str
    display_name: str
    bg_hex: str
    accent_hex: str
    secondary_hex: str
    text_hex: str
    ambience_style: str
    pacing_sec_per_beat: float
    preferred_archetypes: tuple[str, ...]
    badge_prefix: str


NICHE_PROFILES: dict[str, NicheProfile] = {
    "universe_space": NicheProfile(
        niche_id="universe_space",
        display_name="Universe & Space",
        bg_hex="#070B16",
        accent_hex="#56B4E9",
        secondary_hex="#E6A23C",
        text_hex="#F2F6FA",
        ambience_style="deep_sub_space_drone",
        pacing_sec_per_beat=4.8,
        preferred_archetypes=("scientific_diagram", "historical_environment", "kinetic_thesis"),
        badge_prefix="SPACE VISUALIZATION",
    ),
    "history": NicheProfile(
        niche_id="history",
        display_name="History",
        bg_hex="#11100E",
        accent_hex="#D4A359",
        secondary_hex="#8E3B2E",
        text_hex="#F4EFE6",
        ambience_style="warm_archival_drone",
        pacing_sec_per_beat=5.0,
        preferred_archetypes=("historical_environment", "archival_document", "geographic_theater", "kinetic_thesis"),
        badge_prefix="HISTORICAL RECONSTRUCTION",
    ),
    "mystery": NicheProfile(
        niche_id="mystery",
        display_name="Mystery",
        bg_hex="#0B0E12",
        accent_hex="#C9A227",
        secondary_hex="#5E7A8A",
        text_hex="#ECEFF1",
        ambience_style="low_tension_pulse",
        pacing_sec_per_beat=4.5,
        preferred_archetypes=("archival_document", "geographic_theater", "historical_environment"),
        badge_prefix="INVESTIGATIVE RECONSTRUCTION",
    ),
    "ocean": NicheProfile(
        niche_id="ocean",
        display_name="Ocean",
        bg_hex="#05131C",
        accent_hex="#2AB7CA",
        secondary_hex="#74C69D",
        text_hex="#EBF5F7",
        ambience_style="abyssal_current_bed",
        pacing_sec_per_beat=5.2,
        preferred_archetypes=("scientific_diagram", "geographic_theater", "historical_environment"),
        badge_prefix="OCEANOGRAPHIC VISUALIZATION",
    ),
    "ancient_civilizations": NicheProfile(
        niche_id="ancient_civilizations",
        display_name="Ancient Civilizations",
        bg_hex="#16110B",
        accent_hex="#D99B52",
        secondary_hex="#A44A3F",
        text_hex="#F6EFE2",
        ambience_style="resonant_stone_bed",
        pacing_sec_per_beat=5.2,
        preferred_archetypes=("architectural_cutaway", "geographic_theater", "historical_environment", "archival_document"),
        badge_prefix="ANCIENT RECONSTRUCTION",
    ),
    "inventions_tech": NicheProfile(
        niche_id="inventions_tech",
        display_name="Inventions & Technology",
        bg_hex="#0D1117",
        accent_hex="#3FB950",
        secondary_hex="#58A6FF",
        text_hex="#F0F6FC",
        ambience_style="precision_tick_bed",
        pacing_sec_per_beat=4.4,
        preferred_archetypes=("architectural_cutaway", "scientific_diagram", "kinetic_thesis"),
        badge_prefix="TECHNICAL ILLUSTRATION",
    ),
    "science_facts": NicheProfile(
        niche_id="science_facts",
        display_name="Science & Facts",
        bg_hex="#0B1020",
        accent_hex="#F2C14E",
        secondary_hex="#4EA8DE",
        text_hex="#F3F5F9",
        ambience_style="clean_synth_pad",
        pacing_sec_per_beat=4.2,
        preferred_archetypes=("scientific_diagram", "kinetic_thesis", "geographic_theater"),
        badge_prefix="SCIENTIFIC ILLUSTRATION",
    ),
}


def get_niche_profile(niche_id: str) -> NicheProfile:
    key = (niche_id or "").strip().lower()
    if key not in NICHE_PROFILES:
        raise ValueError(f"Unsupported niche '{niche_id}'. Valid niches: {sorted(NICHE_PROFILES.keys())}")
    return NICHE_PROFILES[key]
