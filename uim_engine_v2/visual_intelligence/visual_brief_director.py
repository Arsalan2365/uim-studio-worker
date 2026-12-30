"""Phase 4 Universal Narration-to-Visual Brief Director (`uim.visual_brief.v1`).

Translates any documentary narration beat into a 17-field executable visual brief
strictly from narrative meaning, domain-agnostically (history, science, engineering,
space, astronomy, mystery, ocean, human/societal — zero topic hardcoding).
Enforces scene-level visual diversity and consults CreativeMemoryStore.
"""

from __future__ import annotations

import re
from typing import Any

from .capability_registry import CapabilityRegistry
from .creative_memory import CreativeMemoryStore

NARRATIVE_MODES = (
    "mechanism_reveal",
    "chronological_shift",
    "geographic_context",
    "comparative_contrast",
    "cause_and_effect",
    "quantitative_scale",
    "archival_evidence",
    "human_story",
    "cosmic_scale",
    "thesis_statement",
)

VISUAL_TREATMENTS = (
    "exploded_diagram",
    "timeline_progression",
    "real_geo_map",
    "comparative_split_graphic",
    "cause_effect_flow",
    "scale_comparison_graphic",
    "data_metric_chart",
    "archival_plate_composite",
    "atmospheric_scene_plate",
    "kinetic_statement",
)

_MODE_TO_TREATMENT_CANDIDATES: dict[str, tuple[str, ...]] = {
    "mechanism_reveal": ("exploded_diagram", "cause_effect_flow", "scale_comparison_graphic"),
    "chronological_shift": ("timeline_progression", "archival_plate_composite", "atmospheric_scene_plate"),
    "geographic_context": ("real_geo_map", "atmospheric_scene_plate", "scale_comparison_graphic"),
    "comparative_contrast": ("comparative_split_graphic", "data_metric_chart", "cause_effect_flow"),
    "cause_and_effect": ("cause_effect_flow", "exploded_diagram", "timeline_progression"),
    "quantitative_scale": ("data_metric_chart", "scale_comparison_graphic", "exploded_diagram"),
    "archival_evidence": ("archival_plate_composite", "atmospheric_scene_plate", "timeline_progression"),
    "human_story": ("atmospheric_scene_plate", "timeline_progression", "comparative_split_graphic"),
    "cosmic_scale": ("scale_comparison_graphic", "exploded_diagram", "atmospheric_scene_plate"),
    "thesis_statement": ("kinetic_statement", "atmospheric_scene_plate", "cause_effect_flow"),
}

_PALETTE_BY_CATEGORY: dict[str, dict[str, tuple[int, int, int]]] = {
    "history": {"bg": (18, 16, 14), "accent": (228, 178, 78), "secondary": (152, 186, 212), "ink": (244, 238, 224)},
    "science": {"bg": (12, 19, 28), "accent": (78, 206, 218), "secondary": (236, 184, 86), "ink": (238, 244, 250)},
    "engineering": {"bg": (15, 18, 24), "accent": (235, 162, 66), "secondary": (96, 186, 226), "ink": (242, 240, 232)},
    "space": {"bg": (8, 11, 22), "accent": (112, 188, 255), "secondary": (246, 194, 88), "ink": (240, 245, 255)},
    "mystery": {"bg": (14, 13, 20), "accent": (214, 152, 86), "secondary": (146, 164, 212), "ink": (240, 235, 226)},
    "human": {"bg": (20, 16, 15), "accent": (224, 150, 82), "secondary": (162, 192, 176), "ink": (246, 240, 230)},
}


def _extract_numbers_and_years(text: str) -> list[str]:
    found = re.findall(r"\b(?:\d{1,4}(?:,\d{3})*(?:\.\d+)?(?:\s?(?:%|km|mi|m|mm|cm|kg|tons?|years?|bce|bc|ad|ce|million|billion|kelvin|°c|°f|hz|nm))?)\b", text, flags=re.I)
    dedup: list[str] = []
    for item in found:
        cleaned = item.strip()
        if cleaned and cleaned not in dedup:
            dedup.append(cleaned)
    return dedup[:5]


_TRAILING_DANGLING_WORDS = {
    "a", "an", "the", "of", "in", "on", "at", "to", "for", "by", "with",
    "from", "into", "onto", "over", "under", "as", "is", "are", "was",
    "were", "be", "been", "and", "or", "but", "that", "which", "who",
    "why", "how", "where", "when", "while", "its", "their", "this", "these",
}

_LEADING_FILLER_PHRASES = (
    "in this chapter, we examine",
    "in this chapter we examine",
    "in this chapter",
    "in this section",
    "understanding this development helps explain why",
    "understanding this development helps explain how",
    "understanding this development helps explain",
    "this development helps explain why",
    "this development helps explain how",
    "this development helps explain",
    "we examine",
    "its role in the story of",
)

_LEADING_DANGLING_CONNECTORS = frozenset({"why", "how", "that", "which", "where", "when", "and", "but", "or", "so"})


def _clean_editorial_text(text: str) -> str:
    """Remove raw Wikipedia coordinates, foreign-script/language parentheticals, academic abstract headers, BOMs, and noisy prefixes."""
    s = str(text or "").replace("\ufeff", "").replace("\u200b", "")
    # Strip leading academic abstract markers like "▪ Abstract ", "Abstract: ", "Summary: "
    s = re.sub(r"^\s*[▪•·*\-–—]*\s*(?:abstract|summary|background)\s*[:\-–—]?\s+", "", s, flags=re.I)
    # Strip DMS/decimal coordinate blocks like "35°53′23″N 23°18′28″E / 35.8897°N 23.3078°E / 35.8897; 23.3078"
    s = re.sub(
        r"\b\d{1,3}°(?:\d{1,2}[′'])?(?:\d{1,2}(?:\.\d+)?[″\"])?[NSEW]\b(?:\s*[/;,]?\s*(?:\d{1,3}(?:\.\d+)?°?(?:\d{1,2}[′'])?(?:\d{1,2}(?:\.\d+)?[″\"])?[NSEW]?|\d{1,3}\.\d+))*",
        " ",
        s,
    )
    # Strip stray slash-number fragments like "/ 35" or "3078°E"
    s = re.sub(r"\s*/\s*\d+(?:\.\d+)?\b", " ", s)
    # Strip parenthetical foreign scripts / transliterations containing non-Latin chars (e.g. "(Greek: ναυάγιο των)")
    s = re.sub(r"\([^)]*[\u0370-\u03FF\u0400-\u04FF\u0590-\u05FF\u0600-\u06FF\u4E00-\u9FFF][^)]*\)", " ", s)
    # Strip unmatched trailing parentheticals like "(Greek: ναυάγιο των"
    s = re.sub(r"\([^)]*[\u0370-\u03FF\u0400-\u04FF\u0590-\u05FF\u0600-\u06FF\u4E00-\u9FFF].*$", " ", s)
    # Strip encyclopedia foreign-language translation / etymology parentheticals like "(Spanish: Canal de Panamá)" or "(Quechua: ...)"
    s = re.sub(
        r"\(\s*(?:Spanish|French|German|Italian|Portuguese|Latin|Greek|Quechua|Arabic|Chinese|Japanese|Russian|Dutch|Turkish|Persian|Sanskrit|Hebrew|Old\s+English|Ancient\s+Greek|lit\.|literally)\s*[:;][^)]{1,140}\)",
        " ",
        s,
        flags=re.I,
    )
    # Strip IPA pronunciation parentheticals and brackets (e.g. "(Quechua: ..., pronounced [taˈwantiŋ ˈsuju])", "(listen)")
    s = re.sub(r"\([^)]*(?:pronounced|\bIPA\b|\blisten\b|ⓘ|ˈ|ˌ)[^)]*\)", " ", s, flags=re.I)
    s = re.sub(r"\[[^\]]*[ˈˌɑɒæəɛɜɪɔʊʌθðʃʒŋɲɾɹɫ][^\]]*\]", " ", s)
    # Strip any remaining Wiki section headings like === Subheading ===
    s = re.sub(r"={2,6}\s*[^=\n]+?\s*={2,6}", " ", s)
    # De-hyphenate OCR/PDF line breaks like "pro- cesses" -> "processes"
    s = re.sub(r"\b([A-Za-z]{3,})-\s+([a-z]{2,})\b", r"\1\2", s)
    # Strip dense inline academic author-year citation lists like "(e.g. Kouveliotou 1999, Harding 1999, Woods & Thompson 2006)"
    s = re.sub(
        r"\(\s*(?:e\.g\.,?\s*|see\s+|cf\.?\s*)?(?:[A-Z][A-Za-z\-&\s]+?\s+(?:19|20)\d{2}[a-z]?(?:\s*[,;]\s*)?){2,}\)",
        " ",
        s,
    )
    # Strip Wikipedia inline citation brackets like [1], [23], [citation needed], [note 2], [a]
    s = re.sub(r"\[(?:\d+|[a-z]|citation needed|note\s*\d+|clarification needed|verification needed)\]", "", s, flags=re.I)
    # Strip empty or whitespace-only parentheses left after stripping
    s = re.sub(r"\(\s*[,;:]?\s*\)", " ", s)
    # Strip unmatched trailing parentheticals like "(e.g." or "(see"
    s = re.sub(r"\([^)]{0,40}$", "", s)
    # Collapse leading orphaned numeric artifact before capitalized phrase (e.g. "3078 Antikythera wreck")
    s = re.sub(r"^\s*\d{3,5}\s+(?=[A-Z])", "", s)
    # Strip meaningless offline-template suffixes
    s = re.sub(r"\s+and\s+its\s+role(?:\s+in\s+the\s+story\s+of\b.*)?$", "", s, flags=re.I)
    # Collapse repeated title echoes like "Antikythera wreck The Antikythera wreck"
    s = re.sub(r"\b([A-Za-z]+\s+[A-Za-z]+)\s+[Tt]he\s+\1\b", r"The \1", s, flags=re.I)
    # Normalize spaces and remove dangling spaces before punctuation (e.g. "Four Parts , was" -> "Four Parts, was")
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"\s+([,.;:!?])", r"\1", s)
    s = s.strip(" ,;:-/")
    return s


def shorten_semantic_phrase(text: str, max_chars: int = 58) -> str:
    """Shorten a phrase strictly on complete word boundaries with zero mid-word cuts."""
    clean = _clean_editorial_text(text)
    if not clean:
        return ""
    stripped_lead = False
    low = clean.lower()
    for lead in _LEADING_FILLER_PHRASES:
        if low.startswith(lead) and len(clean) > len(lead) + 8:
            clean = clean[len(lead):].strip(" ,;:-")
            low = clean.lower()
            stripped_lead = True
    if stripped_lead:
        words = clean.split()
        while len(words) > 2 and words[0].lower().strip(".,;:") in _LEADING_DANGLING_CONNECTORS:
            words.pop(0)
        clean = " ".join(words)
        if clean and clean[0].islower():
            first_tok = clean.split()[0].strip(".,;:-")
            # Preserve mixed-case scientific abbreviations (e.g. mRNA, tRNA, rRNA, cDNA, pH, kHz)
            if not (len(first_tok) >= 2 and any(ch.isupper() for ch in first_tok[1:])):
                clean = clean[0].upper() + clean[1:]
    # Restore canonical casing for common scientific abbreviations anywhere in phrase
    _sci_map = {
        "mrna": "mRNA", "trna": "tRNA", "rrna": "rRNA", "cdna": "cDNA",
        "dna": "DNA", "rna": "RNA", "jwst": "JWST", "co2": "CO2", "ph": "pH",
    }
    if clean:
        restored = []
        for tok in clean.split():
            core = tok.strip(".,;:-()")
            if core.lower() in _sci_map:
                restored.append(tok.replace(core, _sci_map[core.lower()]))
            else:
                restored.append(tok)
        clean = " ".join(restored)

    if len(clean) <= max_chars:
        words = clean.split()
        while len(words) > 2 and words[-1].lower().strip(".,;:") in _TRAILING_DANGLING_WORDS:
            words.pop()
        return " ".join(words).rstrip(" ,;:-")

    words = clean.split()
    kept: list[str] = []
    cur_len = 0
    for w in words:
        add_len = len(w) + (1 if kept else 0)
        if cur_len + add_len > max_chars:
            if not kept:
                # Never slice mid-word on a single long technical term
                kept.append(w)
            break
        kept.append(w)
        cur_len += add_len
    while len(kept) > 2 and kept[-1].lower().strip(".,;:") in _TRAILING_DANGLING_WORDS:
        kept.pop()
    result = " ".join(kept).rstrip(" ,;:-")
    return result


def _strip_meta_narration_prefix(s: str) -> str:
    """Remove boilerplate meta-narration openers (e.g. 'In this chapter, we examine ...')."""
    out = s.strip(" ,;:-")
    for lead in _LEADING_FILLER_PHRASES:
        if out.lower().startswith(lead) and len(out) > len(lead) + 4:
            out = out[len(lead):].strip(" ,;:-")
    words = out.split()
    while len(words) > 2 and words[0].lower().strip(".,;:") in _LEADING_DANGLING_CONNECTORS:
        words.pop(0)
    out = " ".join(words)
    if out and out[0].islower():
        first_tok = out.split()[0].strip(".,;:-")
        if not (len(first_tok) >= 2 and any(ch.isupper() for ch in first_tok[1:])):
            out = out[0].upper() + out[1:]
    return out


def split_semantic_clauses(text: str, *, max_clauses: int = 4, max_chars: int = 128) -> list[str]:
    """Split narration into semantically complete clauses without cutting names, dates, or phrases."""
    clean = _strip_meta_narration_prefix(_clean_editorial_text(text))
    if not clean:
        return []
    parts = [
        _strip_meta_narration_prefix(seg.strip(" ,;.—-"))
        for seg in re.split(
            r"(?<=[.!?])\s+|[;—]+|,\s+(?=(?:and|but|while|whereas|although|though|which|where|when|because|since|so|leading to|resulting in|allowing|similar to)\b)",
            clean,
            flags=re.I,
        )
        if len(seg.strip(" ,;.—-")) >= 10
    ]
    out: list[str] = []
    for part in parts:
        if not part:
            continue
        candidate = part if len(part) <= max_chars else shorten_semantic_phrase(part, max_chars=max_chars)
        candidate = _clean_editorial_text(candidate).rstrip(" ,;:-")
        if len(part) > max_chars:
            cwords = candidate.split()
            while len(cwords) > 4 and cwords[-2].lower() in {"the", "a", "an"} and cwords[-1].lower() in {"cycle", "role", "story", "part", "use", "way", "end", "period", "process"}:
                cwords = cwords[:-2]
            candidate = " ".join(cwords).rstrip(" ,;:-")
        words = candidate.split()
        if len(words) < 3 and len(parts) > 1:
            continue
        if candidate and candidate not in out:
            out.append(candidate)
        if len(out) >= max_clauses:
            break
    if not out:
        fallback = clean if len(clean) <= max_chars else shorten_semantic_phrase(clean, max_chars=max_chars)
        if fallback:
            out.append(fallback)
    return out

def classify_visual_motif(text: str, category: str = "", narrative_mode: str = "") -> str:
    """Classify the shot-level visual motif strictly from the specific narration beat and narrative mode.

    Never hardcodes a single motif per topic or broad category (e.g. a neutron-star beat about
    pulsar beams gets `wave_field_radiation`, while a beat about core collapse gets
    `gravitational_collapse`; a printing-press beat gets `mechanical_press_diffusion`, not
    `optical_lithography_beam`).
    """
    low = _clean_editorial_text(text).lower()
    geo_low = re.sub(r"\bsea\s+level\b", "", low)
    cat = (category or "").lower()
    mode = (narrative_mode or "").lower()

    def _has_any(haystack: str, terms: tuple[str, ...]) -> bool:
        for term in terms:
            if len(term) <= 4 and term.isalpha():
                if re.search(rf"\b{re.escape(term)}\b", haystack):
                    return True
            elif term in haystack:
                return True
        return False

    # 1. Beat-specific physical, geological, radiative, biological, and mechanical processes
    if _has_any(low, ("tectonic", "lithosphere", "subduction", "mantle", "continental drift", "mid-ocean ridge", "fault line", "crustal plate", "earthquake", "seismic", "asthenosphere", "magma", "plate boundary")):
        return "tectonic_plate_boundary"
    if _has_any(low, ("photosynthesis", "chloroplast", "chlorophyll", "sunlight", "photon", "light energy", "carbon dioxide", "oxygen", "glucose", "photovoltaic", "solar radiation", "calvin cycle", "thylakoid", "light-dependent")):
        return "radiant_energy_conversion"
    if _has_any(low, ("printing press", "movable type", "gutenberg", "typesetting", "pamphlet", "woodblock", "ink roller", "platen", "broadsheet", "book production", "print shop", "manuscripts", "literacy", "reformation")):
        return "mechanical_press_diffusion"
    if _has_any(low, ("pulsar", "magnetar", "magnetic field", "radio pulse", "x-ray", "gamma-ray", "electromagnetic", "radiation beam", "rotation period", "spin-down", "dipole", "frequency", "spectrum", "wavelength")):
        return "wave_field_radiation"
    if _has_any(low, ("hydraulic", "lock chamber", "canal lock", "locks lift", "locks lower", "lane of locks", "sluice", "floodgate", "water level", "gravity-fed", "buoyancy", "spillway", "dam chamber", "gatun lake", "freshwater reservoir", "aqueduct", "water channel", "cistern", "siphon")):
        return "hydraulic_chamber"
    if _has_any(low, ("gravitational collapse", "supernova", "event horizon", "singularity", "stellar core", "degenerate matter", "black hole", "neutron degeneracy", "core collapse", "chandrasekhar")):
        return "gravitational_collapse"
    if _has_any(low, ("lithography", "extreme ultraviolet", "euv", "photomask", "silicon wafer", "wafer", "nanometer", "2nm", "3nm", "5nm", "multilayer mirror", "laser beam", "transistor", "microchip")):
        return "optical_lithography_beam"
    if _has_any(low, ("ribosome", "mrna", "rna", "dna", "codon", "polypeptide", "protein", "amino acid", "enzyme", "molecule", "helix", "cell", "cells", "synthesiz", "spike protein", "immune", "vaccine", "antibody", "transcription", "splicing")):
        return "molecular_strand"
    if _has_any(low, ("currency", "financial crisis", "contagion", "central bank", "foreign reserve", "inflation", "devaluation", "capital flow", "monetary", "gdp", "recession", "bailout", "tariff", "oil market", "gold standard", "exchange rate", "bretton woods", "imf", "world bank", "economy", "economic", "trade volume")):
        return "economic_flow_network"
    if mode == "geographic_context" or _has_any(geo_low, ("map", "island", "sea", "coast", "ocean", "aegean", "mediterranean", "route", "strait", "harbor", "peninsula", "latitude", "longitude", "isthmus", "chokepoint", "andes", "shipping lane", "territory", "corridor", "frontier")):
        return "cartographic_atlas"
    if _has_any(low, ("telescope", "lagrange", "l2", "sunshield", "infrared", "spacecraft", "satellite", "observatory", "jwst", "webb", "deep space", "solar orbit", "halo orbit", "orbiting")):
        return "orbital_observatory"
    if _has_any(low, ("olympiad", "olympic", "calendar", "eclipse", "lunar", "solar cycle", "planet", "zodiac", "constellation", "saros", "metonic", "four-year cycle")):
        return "astronomical_cycles"
    if cat == "biography" or _has_any(low, ("biography", "born in", "mathematician", "pioneer", "analytical engine", "visionary", "lifelong", "notebook", "correspondence", "inventor", "career", "chief engineer", "resigned", "appointed")):
        return "biographical_arc"
    if _has_any(low, ("gear", "orrery", "clockwork", "epicyclic", "pinion", "axle", "shaft", "dial", "crank", "mechanism", "mechanical", "wheel", "bearing", "turbine", "locomotive", "piston", "boiler", "steam pressure")):
        return "interlocking_gears"
    if _has_any(low, ("wreck", "shipwreck", "salvage", "diver", "fragment", "excavat", "museum", "artifact", "manuscript", "photograph", "archival", "discovered in", "recovered", "survey", "chronicle", "khipu", "treaty", "charter")):
        return "archival_dossier"
    if _has_any(low, ("dust bowl", "drought", "migration", "volcan", "eruption", "caldera", "ash", "climate", "famine", "storm", "erosion", "soil", "glacier", "forest", "ecosystem", "coral", "reef")):
        return "environmental_terrain"
    if any(k in low for k in ("neutron star", "stellar", "galaxy", "cosmos", "supergiant")):
        return "gravitational_collapse"
    # 2. Universal reusable editorial compositions driven by narration meaning & communicative purpose
    # (dramatically reduces catch-all reliance on `stratified_layers`)
    if _has_any(low, ("migration", "voyage", "expedition", "march", "campaign", "trade route", "spread across", "expanded into", "transported", "shipped", "crossed the", "corridor")):
        return "geographic_movement_vector"
    if _has_any(low, ("treaty", "empire", "senate", "parliament", "government", "institution", "council", "ministry", "authority", "alliance", "federation", "kingdom", "dynasty", "law", "regulation", "administration", "policy")):
        return "institutional_power_graph"
    if _has_any(low, ("worker", "workers", "labor", "citizen", "citizens", "community", "communities", "family", "families", "people", "human", "soldier", "merchant", "artisan", "scholar", "eyewitness", "daily life", "inhabitants")):
        return "human_scale_vignette"
    if _has_any(low, ("aftermath", "consequence", "consequences", "legacy", "impact", "collapse", "downfall", "resulted in", "triggered", "reshaping", "transformed", "lasting effect", "crisis")):
        return "consequence_aftermath_ripple"
    if _has_any(low, ("transition", "era", "epoch", "century", "centuries", "revolution", "shift from", "replaced by", "gave way to", "reform", "modernization", "industrialization")):
        return "historical_transition_arc"
    if mode == "archival_evidence" or _has_any(low, ("evidence", "inscription", "record", "records", "documented", "archive", "measurement", "observation", "witnessed", "proved", "confirmed")):
        return "evidence_reveal_frame"
    if mode == "chronological_shift" or len(re.findall(r"\b(?:1[0-9]{3}|20[0-2][0-9])\b", low)) >= 2:
        return "chronological_shift_ledger"
    if _has_any(low, ("layer", "layers", "stratum", "strata", "crust", "sediment", "tier", "hierarchy", "stack")):
        return "stratified_layers"
    if mode == "cause_effect":
        return "consequence_aftermath_ripple"
    return "conceptual_bridge_diagram"


def _extract_key_entities(text: str, fallback: str) -> list[str]:
    clean = _clean_editorial_text(text)
    caps = re.findall(r"\b[A-Z][a-zA-Z0-9\-]{2,}(?:(?:\s+of(?:\s+the)?|\s+the)?\s+[A-Z][a-zA-Z0-9\-]{2,}){0,3}\b", clean)
    stop = {
        "The", "This", "That", "When", "Where", "While", "After", "Before",
        "Because", "However", "Instead", "Across", "Inside", "During", "Within",
        "Since", "Understanding", "Today", "Here", "There", "These", "Those",
        "Although", "Despite", "Through", "Between", "Around", "Beyond",
        "How", "Why", "What", "Into", "Onto", "Over", "Under", "From", "With",
        "About", "Against", "Without", "Towards", "Toward", "Near", "Along",
        "In", "On", "At", "To", "For", "By", "Of", "And", "Or", "But",
    }
    out: list[str] = []
    for c in caps:
        toks = c.split()
        while toks and toks[0] in stop:
            toks.pop(0)
        while toks and toks[-1] in stop:
            toks.pop()
        cleaned_ent = " ".join(toks).strip()
        if not cleaned_ent or len(cleaned_ent) < 3:
            continue
        if cleaned_ent not in out:
            out.append(cleaned_ent)
    if not out and fallback:
        out.append(_clean_editorial_text(fallback) or fallback)
    return out[:4]



_CAUSAL_SPLIT_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\s+because\s+", "effect_then_cause"),
    (r"\s+triggered\s+", "cause_then_effect"),
    (r"\s+caused\s+", "cause_then_effect"),
    (r"\s+led\s+to\s+", "cause_then_effect"),
    (r"\s+resulting\s+in\s+", "cause_then_effect"),
    (r"\s+therefore\s+", "cause_then_effect"),
    (r"\s+drives\s+", "cause_then_effect"),
    (r"\s+lifts\s+", "cause_then_effect"),
    (r"\s+forces\s+", "cause_then_effect"),
    (r"\s+collapses\s+into\s+", "cause_then_effect"),
    (r"\s+trains\s+", "cause_then_effect"),
    (r"\s+controls\s+", "cause_then_effect"),
    (r"\s+produces\s+", "cause_then_effect"),
    (r"\s+enables\s+", "cause_then_effect"),
)
_UNCERTAIN_EVIDENCE_RE = re.compile(
    r"\b(may|might|possibly|perhaps|debated|disputed|hypothes|theor(?:y|ies)|unknown|uncertain|estimated|speculat|alleged|unclear)\b",
    re.I,
)
_LOCATION_CUE_RE = re.compile(
    r"\b(?:in|at|across|through|near|off|along)\s+([A-Z][a-zA-Z\-]+(?:\s+[A-Z][a-zA-Z\-]+){0,2})",
)
_ACTION_VERB_RE = re.compile(
    r"\b(collapses?|lifts?|trains?|controls?|prints?|triggers?|causes?|invades?|conquers?|rotates?|focuses?|flows?|devalues?|calculates?|predicts?|absorbs?|reflects?|transmits?|excavates?|reconstructs?|connects?)\b",
    re.I,
)


def extract_causal_pair(text: str) -> dict[str, str] | None:
    """Extract a genuine cause -> effect relationship from narration when explicitly present."""
    clean = _strip_meta_narration_prefix(_clean_editorial_text(text))
    if not clean or len(clean.split()) < 5:
        return None
    for pat, direction in _CAUSAL_SPLIT_PATTERNS:
        m = re.search(pat, clean, flags=re.I)
        if not m:
            continue
        left = clean[: m.start()].strip(" ,;:-.")
        right = clean[m.end() :].strip(" ,;:-.")
        verb = m.group(0).strip()
        if len(left.split()) >= 2 and len(right.split()) >= 2:
            if direction == "effect_then_cause":
                cause_txt, effect_txt = right, left
            else:
                cause_txt = left
                effect_txt = f"{verb.capitalize()} {right}" if verb.lower() in ("lifts", "drives", "trains", "controls", "produces", "enables", "forces", "collapses into") else right
            return {
                "cause": shorten_semantic_phrase(cause_txt, max_chars=92),
                "connector": verb,
                "effect": shorten_semantic_phrase(effect_txt, max_chars=92),
            }
    return None


_SPATIAL_REL_RE = re.compile(
    r"\b(connects?\s+[^,.;]{3,45}\s+(?:to|with)\s+[^,.;]{3,45}|across\s+[^,.;]{3,40}|beneath\s+[^,.;]{3,40}|above\s+[^,.;]{3,35}|between\s+[^,.;]{3,45}\s+and\s+[^,.;]{3,40}|inside\s+[^,.;]{3,35}|along\s+[^,.;]{3,40})\b",
    flags=re.I,
)


def analyze_narrative_beat(
    text: str,
    *,
    category: str = "",
    topic: str = "",
    has_verified_plate: bool = False,
    previously_established: list[str] | None = None,
) -> dict[str, Any]:
    """Extract structured narrative understanding for a single documentary narration beat."""
    clean = _strip_meta_narration_prefix(_clean_editorial_text(text))
    low = clean.lower()
    cat = (category or "").strip().lower()

    entities = _extract_key_entities(clean, fallback=topic)
    dates = re.findall(r"\b(?:\d{1,4}\s?(?:BCE|BC|CE|AD)|1[0-9]{3}|20[0-2][0-9]|\d+(?:st|nd|rd|th)\s+century)\b", clean, flags=re.I)
    locations = list(dict.fromkeys(m.group(1).strip() for m in _LOCATION_CUE_RE.finditer(clean)))[:4]
    actions = list(dict.fromkeys(m.group(1).lower() for m in _ACTION_VERB_RE.finditer(clean)))[:5]
    causal_pair = extract_causal_pair(clean)

    # Classify abstract concept vs physical process vs system vs biography vs historical event
    if any(k in low for k in ("hydraulic", "lock", "gravity", "neutron", "black hole", "mrna", "ribosome", "protein", "immune", "laser", "lithography", "wafer", "gear", "valve", "orbit", "wave", "plasma", "molecule", "tectonic", "lithosphere", "subduction", "mantle", "photosynthesis", "chloroplast", "photon", "printing press", "movable type", "pulsar", "magnetar", "magnetic field", "enzyme", "catalyst")):
        process_kind = "physical_process"
    elif any(k in low for k in ("currency", "financial", "crisis", "contagion", "bank", "inflation", "debt", "market", "trade", "capital", "economy", "economic")) or cat == "economics":
        process_kind = "economic_system"
    elif any(k in low for k in ("strait", "canal", "border", "coast", "island", "ocean", "andes", "route", "chokepoint", "empire")) or cat == "geography":
        process_kind = "geographic_spatial"
    elif any(k in low for k in ("born", "career", "biography", "legacy", "mathematician", "pioneer", "notebook", "visionary")) or cat == "biography":
        process_kind = "human_biography"
    elif dates or cat == "history":
        process_kind = "historical_event"
    else:
        process_kind = "abstract_concept"

    # Evidence strength & reconstruction distinction
    is_uncertain = bool(_UNCERTAIN_EVIDENCE_RE.search(clean))
    metrics = _extract_numbers_and_years(clean)
    if has_verified_plate:
        evidence_strength = "verified_archival"
        is_reconstruction = False
        evidence_disclosure = "Archival Evidence"
    elif is_uncertain:
        evidence_strength = "uncertain_or_disputed"
        is_reconstruction = True
        evidence_disclosure = "Disputed / Uncertain Hypothesis — Procedural Visualization"
    elif metrics and process_kind in ("physical_process", "economic_system", "geographic_spatial"):
        evidence_strength = "empirical_data"
        is_reconstruction = True
        evidence_disclosure = "Data-Grounded Procedural Visualization"
    elif process_kind in ("physical_process", "economic_system", "geographic_spatial"):
        evidence_strength = "established_consensus"
        is_reconstruction = True
        evidence_disclosure = "Procedural Scientific / Structural Reconstruction"
    else:
        evidence_strength = "reconstructed_hypothesis"
        is_reconstruction = True
        evidence_disclosure = "Editorial Reconstruction"

    primary_subj = entities[0] if entities else (topic or "the subject")
    if causal_pair:
        takeaway = f"Understand how {causal_pair['cause']} leads to {causal_pair['effect']}."
    elif process_kind == "physical_process":
        takeaway = f"Understand the physical mechanism behind {primary_subj}."
    elif process_kind == "economic_system":
        takeaway = f"Understand the economic incentives, flows, and consequences of {primary_subj}."
    elif process_kind == "geographic_spatial":
        takeaway = f"Understand the geographic position and strategic movement around {primary_subj}."
    elif process_kind == "human_biography":
        takeaway = f"Understand the life, decisions, and historical impact of {primary_subj}."
    else:
        takeaway = f"Understand the key evidence and significance of {primary_subj}."

    spatial_rels = list(dict.fromkeys(" ".join(m.group(1).split()) for m in _SPATIAL_REL_RE.finditer(clean)))[:3]
    quant_data = [
        m for m in metrics
        if not re.fullmatch(r"(?:1[0-9]{3}|20[0-2][0-9])", m.strip())
    ]
    prev_est = list(previously_established or [])
    new_entities = [e for e in entities if e.lower() not in {pe.lower() for pe in prev_est}]
    if causal_pair:
        comm_purpose = f"Show how {causal_pair['cause']} drives {causal_pair['effect']} for {primary_subj}."
    elif spatial_rels:
        comm_purpose = f"Clarify the spatial relationship ({spatial_rels[0]}) for {primary_subj}."
    elif quant_data:
        comm_purpose = f"Make the measured scale ({', '.join(quant_data[:2])}) of {primary_subj} visually concrete."
    elif actions:
        comm_purpose = f"Visualize how {primary_subj} {actions[0]} in context."
    else:
        comm_purpose = takeaway

    return {
        "entities": entities,
        "new_entities": new_entities,
        "locations": locations,
        "dates": list(dict.fromkeys(dates))[:4],
        "actions": actions,
        "causal_pair": causal_pair,
        "spatial_relationships": spatial_rels,
        "quantitative_data": quant_data,
        "process_kind": process_kind,
        "evidence_strength": evidence_strength,
        "is_reconstruction": is_reconstruction,
        "evidence_disclosure": evidence_disclosure,
        "viewer_takeaway": takeaway,
        "communicative_purpose": comm_purpose,
        "previously_established_visuals": prev_est[-8:],
    }


def classify_narrative_mode(text: str, visual_technique: str = "", category: str = "") -> str:
    low = text.lower()
    # Avoid treating elevation phrase "sea level" as a map trigger for physical/mechanical explanations
    geo_low = re.sub(r"\bsea\s+level\b", "", low)
    is_micro_science = any(k in low for k in ("mrna", "ribosome", "protein", "vaccine", "immune", "antibody", "lithography", "wafer", "nanometer", "2nm", "neutron star", "black hole"))
    if visual_technique == "map" or (
        not is_micro_science
        and any(k in geo_low for k in ("island", "sea", "coast", "ocean", "route", "strait", "chokepoint", "migrated", "miles", "kilometers", "continent", "region", "mountain", "valley", "andes", "isthmus"))
    ):
        return "geographic_context"
    if any(k in low for k in ("gear", "mechanism", "ribosome", "protein", "mrna", "vaccine", "immune", "hydraulic", "lock", "chamber", "mirror", "shield", "circuit", "engine", "valve", "lens", "axle", "shaft", "assembly", "lithography", "wafer", "neutron star", "black hole", "inside")):
        return "mechanism_reveal"
    if any(k in low for k in ("versus", "unlike", "compared", "whereas", "however", "difference", "before and after", "contrast")):
        return "comparative_contrast"
    if any(k in low for k in ("because", "triggered", "caused", "consequence", "chain reaction", "led to", "resulted", "therefore")):
        return "cause_and_effect"
    if any(k in low for k in ("orbit", "lagrange", "galaxy", "infrared", "light-year", "planet", "solar", "eclipse", "telescope")):
        return "cosmic_scale"
    if re.search(r"\b(1\d{3}|20\d{2}|\d+\s*(bce|bc|ce|ad|century|decades?))\b", low):
        return "chronological_shift"
    if len(_extract_numbers_and_years(text)) >= 2 or any(k in low for k in ("percent", "%", "million", "billion", "degrees", "temperature", "ratio")):
        return "quantitative_scale"
    if visual_technique == "archival_footage" or any(k in low for k in ("wreck", "artifact", "photograph", "fragment", "manuscript", "expedition", "discovered", "excavat")):
        return "archival_evidence"
    if any(k in low for k in ("families", "farmers", "people", "survivors", "workers", "community", "children", "migration", "village")):
        return "human_story"
    return "thesis_statement"


def _infer_information_dimensions(text: str, mode: str, category: str) -> list[str]:
    low = (text or "").lower()
    dims: list[str] = []
    if mode == "geographic_context" or any(k in low for k in ("island", "sea", "coast", "ocean", "route", "region", "orbit", "location")):
        dims.append("spatial")
    if mode == "chronological_shift" or re.search(r"\b(1\d{3}|20\d{2}|bce|bc|ce|century|decade|year)\b", low):
        dims.append("chronological")
    if mode == "cause_and_effect" or any(k in low for k in ("because", "caused", "triggered", "resulted", "led to", "consequence")):
        dims.append("causal")
    if mode == "comparative_contrast" or any(k in low for k in ("versus", "unlike", "compared", "whereas", "contrast", "difference")):
        dims.append("comparative")
    if mode == "quantitative_scale" or len(_extract_numbers_and_years(low)) >= 1:
        dims.append("statistical")
    if mode == "mechanism_reveal" or any(k in low for k in ("gear", "mechanism", "ribosome", "protein", "circuit", "engine", "telescope", "valve")):
        dims.append("physical")
    if category in ("science", "space", "engineering") or any(k in low for k in ("rna", "dna", "molecule", "orbit", "gravity", "infrared", "quantum", "wave")):
        dims.append("scientific")
    if category == "history" or mode == "archival_evidence":
        dims.append("historical")
    if mode == "human_story" or any(k in low for k in ("families", "survivors", "people", "workers", "community", "migration")):
        dims.append("emotional")
    if not dims:
        dims.append("abstract")
    return list(dict.fromkeys(dims))


def _capabilities_for_treatment(treatment: str, motif: str) -> tuple[list[str], list[str]]:
    """Map selected visual concept to real verified capabilities + composable primitive layer stack."""
    if treatment == "real_geo_map":
        return ["geographic_cartography", "kinetic_typography", "compositing_lighting_camera"], [
            "natural_earth_coastline_base",
            "cached_blue_marble_imagery",
            "coordinate_route_overlay",
            "location_pin_annotations",
            "camera_framing_crop",
        ]
    if treatment == "archival_plate_composite":
        return ["archival_plate_presentation", "kinetic_typography", "compositing_lighting_camera"], [
            "verified_sha256_plate",
            "restrained_ken_burns_motion",
            "editorial_header",
            "content_fitted_detail_card",
        ]
    if treatment == "exploded_diagram":
        return ["mechanical_structural_viz", "procedural_2d_graphics", "kinetic_typography"], [
            "backdrop_vignette_grid",
            f"animated_motif:{motif}",
            "leader_line_connectors",
            "content_fitted_callout_stack",
        ]
    if treatment == "timeline_progression":
        return ["procedural_2d_graphics", "kinetic_typography"], [
            "animated_chronology_axis",
            "verified_milestone_nodes",
            "date_metric_badges",
        ]
    if treatment == "cause_effect_flow":
        return ["procedural_2d_graphics", "kinetic_typography"], [
            "semantic_stage_cards",
            "animated_causal_connectors",
            "stage_progress_bars",
        ]
    if treatment == "data_metric_chart":
        return ["data_metric_visualization", "kinetic_typography"], [
            "calibrated_axis_grid",
            "animated_metric_bars",
            "numeric_value_labels",
        ]
    if treatment == "scale_comparison_graphic":
        return ["data_metric_visualization", "kinetic_typography"], [
            "proportional_scale_geometry",
            "fitted_comparison_labels",
        ]
    if treatment == "comparative_split_graphic":
        return ["data_metric_visualization", "kinetic_typography"], [
            "split_comparison_panels",
            "animated_divider_badge",
            "contrast_metric_bars",
        ]
    if treatment == "kinetic_statement":
        return ["kinetic_typography", "compositing_lighting_camera"], [
            "editorial_statement_card",
            "word_highlight_underline",
            "continuous_progress_rail",
        ]
    return ["procedural_2d_graphics", "mechanical_structural_viz", "kinetic_typography"], [
        f"procedural_illustration:{motif}",
        "content_fitted_insight_cards",
        "ambient_camera_drift",
    ]


def build_visual_decision_record(
    *,
    brief: dict[str, Any],
    candidates_considered: list[str],
    has_verified_asset: bool,
    registry: CapabilityRegistry | None = None,
) -> dict[str, Any]:
    """Build a structured, explainable `uim.visual_decision_record.v1` for a single narration beat."""
    reg = registry or CapabilityRegistry()
    treatment = str(brief.get("visual_treatment") or "atmospheric_scene_plate")
    mode = str(brief.get("narrative_mode") or "thesis_statement")
    motif = str(brief.get("visual_motif") or "stratified_layers")
    category = str(brief.get("category") or "history")
    excerpt = str(brief.get("narration_excerpt") or "")
    headline = str(brief.get("headline_text") or "")

    dims = _infer_information_dimensions(excerpt, mode, category)
    req_caps, layers = _capabilities_for_treatment(treatment, motif)
    requires_motion = mode in ("mechanism_reveal", "cause_and_effect", "geographic_context", "chronological_shift")
    gap = reg.resolve_capability_gap(
        required_capabilities=req_caps,
        narrative_mode=mode,
        has_verified_asset=has_verified_asset,
        requires_process_motion=requires_motion,
    )
    alternatives = [c for c in candidates_considered if c != treatment]
    if not alternatives:
        alternatives = [c for c in ("exploded_diagram", "cause_effect_flow", "timeline_progression") if c != treatment][:2]

    evidence_refs: list[str] = []
    if has_verified_asset:
        evidence_refs.append("local_verified_archival_plate")
    if treatment == "real_geo_map":
        evidence_refs.append("offline_natural_earth_and_blue_marble_cache")
    if brief.get("key_metrics"):
        evidence_refs.append(f"extracted_metrics:{len(brief['key_metrics'])}")
    if not evidence_refs:
        evidence_refs.append("narration_text_only")
    confidence = 0.90 if (has_verified_asset or treatment == "real_geo_map") else (0.76 if brief.get("key_metrics") else 0.68)

    nu = brief.get("narrative_understanding") or {}
    return {
        "schema": "uim.visual_decision_record.v1",
        "narrative_intent": f"Communicate {mode.replace('_', ' ')} for '{headline}'.",
        "viewer_learning_objective": str(nu.get("viewer_takeaway") or f"Understand the {', '.join(dims[:2])} relationships behind '{headline}'."),
        "evidence_strength": str(nu.get("evidence_strength") or ("verified_archival" if has_verified_asset else "reconstructed_hypothesis")),
        "is_reconstruction": bool(nu.get("is_reconstruction", not has_verified_asset)),
        "evidence_disclosure": str(nu.get("evidence_disclosure") or ("Archival Evidence" if has_verified_asset else "Procedural Reconstruction")),
        "information_dimensions": dims,
        "evidence_references": evidence_refs,
        "evidence_confidence": confidence,
        "selected_visual_concept": f"{treatment} ({motif})",
        "alternative_concepts_considered": alternatives,
        "selection_rationale": (
            f"Selected '{treatment}' composed with motif '{motif}' to communicate {', '.join(dims[:2])} "
            f"information directly from narration while avoiding consecutive repetition."
        ),
        "required_capabilities": req_caps,
        "composition_layers": layers,
        "camera_strategy": f"{brief.get('camera_motion', 'gentle_push')} (framing_variant={brief.get('camera_framing_variant', 0)})",
        "motion_progression": "continuous_progress_driven_0_to_1",
        "continuity_constraints": {
            "subtitle_safe_zone_bottom_pct": brief.get("subtitle_safe_zone_bottom_pct", 18),
            "no_repeated_consecutive_treatment": True,
            "framing_variant": int(brief.get("camera_framing_variant") or 0),
        },
        "expected_visual_outcome": f"Clear, readable {treatment.replace('_', ' ')} with complete semantic clauses and zero static freeze.",
        "qa_criteria": [
            "semantic_relevance",
            "no_dark_or_blank_frame",
            "no_static_freeze",
            "readable_content_fitted_cards",
            "no_unsupported_placeholder_labels",
            "distinct_framing_on_repeated_subject",
        ],
        "capability_gap_resolution": gap,
        "known_limitations": [gap["limitation_note"]] if gap.get("limitation_note") else [],
    }


class VisualBriefDirector:
    """Produces 17-field `uim.visual_brief.v1` briefs with strict diversity enforcement."""

    SCHEMA = "uim.visual_brief.v1"

    def __init__(
        self,
        memory: CreativeMemoryStore | None = None,
        capability_registry: CapabilityRegistry | None = None,
    ) -> None:
        self.memory = memory
        self.capability_registry = capability_registry or CapabilityRegistry()

    def build_shot_brief(
        self,
        *,
        shot: dict[str, Any],
        topic: str,
        category: str,
        chapter_title: str,
        recent_treatments: list[str],
        has_verified_plate: bool = False,
        used_excerpts: set[str] | None = None,
        framing_counter: dict[str, int] | None = None,
        supporting_claims: list[dict[str, Any]] | None = None,
        recent_motifs: list[str] | None = None,
        established_visuals: list[str] | None = None,
    ) -> dict[str, Any]:
        raw_text = str(shot.get("description") or "").strip()
        text = _clean_editorial_text(raw_text) or raw_text
        technique = str(shot.get("visual_technique") or "editorial_2d")
        narrative_understanding = analyze_narrative_beat(
            text,
            category=category,
            topic=topic,
            has_verified_plate=has_verified_plate,
            previously_established=established_visuals,
        )
        mode = classify_narrative_mode(text, visual_technique=technique, category=category)
        candidates = list(_MODE_TO_TREATMENT_CANDIDATES.get(mode, ("atmospheric_scene_plate", "exploded_diagram")))
        non_year_metrics = [
            m for m in _extract_numbers_and_years(text)
            if not re.fullmatch(r"(?:1[0-9]{3}|20[0-2][0-9])", m.strip())
        ]
        if narrative_understanding["process_kind"] == "economic_system":
            if len(non_year_metrics) >= 2 and "data_metric_chart" not in candidates:
                candidates.insert(0, "data_metric_chart")
            elif narrative_understanding.get("causal_pair") and "cause_effect_flow" not in candidates:
                candidates.insert(0, "cause_effect_flow")
            elif "exploded_diagram" not in candidates:
                candidates.insert(0, "exploded_diagram")
        elif narrative_understanding["process_kind"] == "human_biography" and "timeline_progression" not in candidates:
            candidates.insert(0, "timeline_progression")

        # Enforce scene-level diversity: never allow 2 identical consecutive treatments or 3 in last 3 shots
        overused = self.memory.overused_treatments() if self.memory else set()
        prev1 = recent_treatments[-1] if recent_treatments else ""
        prev2 = recent_treatments[-2] if len(recent_treatments) >= 2 else ""

        norm_excerpt = " ".join(text.lower().split())[:120]
        excerpt_repeated = bool(
            (used_excerpts is not None and norm_excerpt in used_excerpts)
            or (self.memory is not None and self.memory.has_recent_excerpt(norm_excerpt))
        )
        pre_clauses = split_semantic_clauses(text, max_clauses=4, max_chars=128)
        has_causal_substance = bool(narrative_understanding.get("causal_pair") or len(pre_clauses) >= 2)

        chosen = candidates[0]
        if technique == "map":
            chosen = "real_geo_map"
        elif technique == "archival_footage" and has_verified_plate and prev1 != "archival_plate_composite":
            chosen = "archival_plate_composite"
        else:
            for cand in candidates:
                if cand == "archival_plate_composite" and not has_verified_plate:
                    continue
                if cand == "real_geo_map" and technique != "map":
                    continue
                # Never pick data_metric_chart without >= 2 real non-year numeric metrics (no fabricated bars)
                if cand == "data_metric_chart" and len(non_year_metrics) < 2:
                    continue
                # Never pick cause_effect_flow without a genuine causal pair or >= 2 semantic clauses
                if cand == "cause_effect_flow" and not has_causal_substance:
                    continue
                # Avoid unnecessary text cards on concrete physical/economic/geographic beats or repeated excerpts
                if cand == "kinetic_statement" and (
                    excerpt_repeated
                    or narrative_understanding["process_kind"] in ("physical_process", "economic_system", "geographic_spatial")
                ):
                    continue
                if cand != prev1 and not (cand == prev2 and cand in overused):
                    chosen = cand
                    break
            else:
                for fallback in VISUAL_TREATMENTS:
                    if fallback in ("archival_plate_composite", "real_geo_map"):
                        continue
                    if fallback == "cause_effect_flow" and not has_causal_substance:
                        continue
                    if fallback == "kinetic_statement" and narrative_understanding["process_kind"] in ("physical_process", "economic_system", "geographic_spatial"):
                        continue
                    if fallback != prev1 and fallback != prev2:
                        chosen = fallback
                        break

        entities = _extract_key_entities(text, fallback=chapter_title or topic)
        metrics = _extract_numbers_and_years(text)
        palette = _PALETTE_BY_CATEGORY.get(category.lower(), _PALETTE_BY_CATEGORY["history"])

        # Extract concise cinematic headline (strictly separate from subtitles, zero mid-word slicing)
        raw_headline = " · ".join(entities[:2]) if len(entities) >= 2 and len(" · ".join(entities[:2])) <= 44 else (
            entities[0] if entities else (chapter_title or topic)
        )
        headline = shorten_semantic_phrase(raw_headline, max_chars=44) or shorten_semantic_phrase(topic, max_chars=44)
        raw_sub = " · ".join(metrics[:2]) if metrics else f"{mode.replace('_', ' ').upper()}"
        sub_label = shorten_semantic_phrase(raw_sub, max_chars=46) or mode.replace("_", " ").upper()

        # Structured callout nodes from complete semantic clauses (zero mid-sentence chopping)
        callout_nodes = split_semantic_clauses(text, max_clauses=4, max_chars=128)
        callout_nodes = [
            c for c in callout_nodes
            if c.lower() not in {"in this chapter", "in this section"}
        ]
        if not callout_nodes:
            callout_nodes = [shorten_semantic_phrase(text or topic, max_chars=108) or topic]

        require_verified_asset = bool(chosen == "archival_plate_composite")
        # Episode theme is tracked separately from the shot-level visual motif!
        episode_theme = classify_visual_motif(topic, category=category)
        motif = classify_visual_motif(text, category=category, narrative_mode=mode)
        # Prevent lazy motif repetition when a beat is actually chronological/archival/quantitative/comparative
        motif_continuity_reason = ""
        rm = list(recent_motifs or [])
        if rm and rm[-1] == motif:
            if len(rm) >= 2 and rm[-2] == motif:
                # 2+ consecutive identical motifs: pivot to beat-appropriate secondary visual structure unless truly same mechanism
                if mode == "chronological_shift":
                    motif = "archival_dossier"
                elif mode == "quantitative_scale" or narrative_understanding.get("quantitative_data"):
                    motif = "conceptual_bridge_diagram"
                elif mode == "geographic_context":
                    motif = "cartographic_atlas"
                else:
                    motif_continuity_reason = f"Continued {motif} across sequential mechanism beats with distinct framing."
            else:
                motif_continuity_reason = f"Purposeful motif continuity on {motif} with evolved framing."
        if framing_counter is not None:
            framing_variant = framing_counter.get(chosen, 0)
            framing_counter[chosen] = framing_variant + 1
        else:
            framing_variant = 0
        # Contextualize repeated headlines with chapter title so cross-chapter cards stay distinct
        if excerpt_repeated and chapter_title and chapter_title.lower() not in headline.lower():
            sub_label = shorten_semantic_phrase(f"{chapter_title.upper()} · {sub_label}", max_chars=48)

        brief = {
            "schema": self.SCHEMA,
            "shot_id": str(shot.get("shot_id") or ""),
            "topic": topic,
            "category": category,
            "narrative_mode": mode,
            "visual_treatment": chosen,
            "visual_motif": motif,
            "episode_theme": episode_theme,
            "camera_framing_variant": framing_variant,
            "excerpt_repeated": excerpt_repeated,
            "visual_thesis": str(narrative_understanding.get("communicative_purpose") or f"Illustrate '{headline}' ({mode.replace('_', ' ')}, motif={motif}) aligned with narration."),
            "communicative_purpose": str(narrative_understanding.get("communicative_purpose") or ""),
            "motif_continuity_reason": motif_continuity_reason,
            "text_density_words": sum(len(n.split()) for n in callout_nodes) + len(headline.split()),
            "primary_subject": entities[0] if entities else (chapter_title or topic),
            "secondary_entities": entities[1:],
            "key_metrics": metrics,
            "headline_text": headline,
            "sub_label": sub_label,
            "callout_nodes": callout_nodes,
            "palette": {k: list(v) for k, v in palette.items()},
            "camera_motion": str(shot.get("motion_profile") or "gentle_push"),
            "subtitle_safe_zone_bottom_pct": 18,
            "require_verified_asset": require_verified_asset,
            "narration_excerpt": text,
            "narrative_understanding": narrative_understanding,
            "evidence_strength": narrative_understanding["evidence_strength"],
            "is_reconstruction": narrative_understanding["is_reconstruction"],
            "evidence_disclosure": narrative_understanding["evidence_disclosure"],
            "causal_pair": narrative_understanding["causal_pair"],
            "allow_illustrative_geo_fallback": bool(motif == "cartographic_atlas"),
        }
        from ..autonomous.research_intelligence import classify_visual_evidence
        ve = classify_visual_evidence(
            visual_treatment=chosen,
            visual_motif=motif,
            has_verified_plate=has_verified_plate,
            supporting_claims=list(supporting_claims or []),
            source_is_sourced_map=bool(chosen == "real_geo_map"),
        )
        brief["visual_evidence_class"] = ve["visual_evidence_class"]
        brief["visual_evidence_disclosure"] = ve["disclosure_label"]
        brief["visual_evidence_note"] = ve["authenticity_note"]
        brief["supporting_claim_ids"] = [
            str(c.get("claim_id")) for c in (supporting_claims or []) if c.get("claim_id")
        ]
        brief["source_urls"] = sorted({
            str(c.get("source_url")) for c in (supporting_claims or []) if str(c.get("source_url") or "").startswith("http")
        })
        brief["decision_record"] = build_visual_decision_record(
            brief=brief,
            candidates_considered=candidates,
            has_verified_asset=has_verified_plate,
            registry=self.capability_registry,
        )
        return brief

    def attach_episode_briefs(self, plan: dict[str, Any]) -> dict[str, Any]:
        topic = str(plan.get("topic") or "Documentary")
        category = str(plan.get("category") or "history")
        plan["episode_theme"] = classify_visual_motif(topic, category=category)
        recent: list[str] = []
        recent_motifs: list[str] = []
        established_visuals: list[str] = []
        used_excerpts: set[str] = set()
        framing_counter: dict[str, int] = {}
        ev_claims = {
            str(c.get("claim_id")): c
            for c in ((plan.get("evidence_graph") or {}).get("claims") or [])
            if isinstance(c, dict) and c.get("claim_id")
        }
        used_framing_keys: set[str] = set()
        recent_transitions: list[str] = []
        transition_palette = ("crossfade", "cut", "wipe_left", "dip_black")
        for ch in plan.get("chapters") or []:
            ch_title = str(ch.get("title") or ch.get("chapter_id") or topic)
            ch_claim_ids = list(ch.get("claim_ids") or [])
            ch_claims = [ev_claims[cid] for cid in ch_claim_ids if cid in ev_claims]
            if not ch_claims and ev_claims:
                ch_claims = list(ev_claims.values())[:3]
            for sh in ch.get("shots") or []:
                has_plate = bool(sh.get("primary_asset") or (sh.get("assets") or {}).get("has_local_primary"))
                brief = self.build_shot_brief(
                    shot=sh,
                    topic=topic,
                    category=category,
                    chapter_title=ch_title,
                    recent_treatments=recent,
                    has_verified_plate=has_plate,
                    used_excerpts=used_excerpts,
                    framing_counter=framing_counter,
                    supporting_claims=ch_claims,
                    recent_motifs=recent_motifs,
                    established_visuals=established_visuals,
                )
                # Ensure unique (treatment, framing_variant, subject) across the entire episode
                tr_name = str(brief.get("visual_treatment") or "")
                subj_low = str(brief.get("primary_subject") or "").strip().lower()
                fvar = int(brief.get("camera_framing_variant") or 0)
                while f"{tr_name}|v{fvar}|{subj_low}" in used_framing_keys:
                    fvar += 1
                brief["camera_framing_variant"] = fvar
                used_framing_keys.add(f"{tr_name}|v{fvar}|{subj_low}")
                # Prevent 3 consecutive identical shot transitions
                tr_obj = sh.get("transition")
                if isinstance(tr_obj, dict) and tr_obj.get("type"):
                    ttype = str(tr_obj["type"])
                    if len(recent_transitions) >= 2 and recent_transitions[-1] == ttype and recent_transitions[-2] == ttype:
                        for alt in transition_palette:
                            if alt != ttype:
                                tr_obj["type"] = alt
                                ttype = alt
                                break
                    recent_transitions.append(ttype)
                sh["visual_brief"] = brief
                recent.append(brief["visual_treatment"])
                recent_motifs.append(str(brief.get("visual_motif") or ""))
                subj = str(brief.get("primary_subject") or "").strip()
                if subj and subj not in established_visuals:
                    established_visuals.append(subj)
                ex_norm = " ".join(str(brief.get("narration_excerpt") or "").lower().split())[:120]
                if ex_norm:
                    used_excerpts.add(ex_norm)
        return plan
