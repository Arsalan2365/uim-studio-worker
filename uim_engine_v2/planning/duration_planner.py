"""Duration-agnostic chapter and scene allocation planner (30s to 60min).

Never hardcodes 12 chapters for every duration. Computes chapter count,
narration word budgets, scene allocations, and conservative CPU-only
resource budgets dynamically from target_duration_sec.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any

SUPPORTED_DURATION_TIERS_SEC: tuple[int, ...] = (
    30,
    60,
    120,
    180,
    300,
    600,
    1200,
    1800,
    2700,
    3600,
)

DEFAULT_WORDS_PER_MINUTE = 145
MIN_SCENE_SEC = 10.0
MAX_CHAPTER_SEC = 300.0  # 5-minute ceiling per chapter for bounded CPU-only RAM/disk


@dataclass(frozen=True)
class ChapterAllocation:
    chapter_index: int
    chapter_id: str
    target_duration_sec: float
    word_budget: int
    scene_count: int
    estimated_ram_mb: int
    estimated_disk_mb: int


@dataclass
class DurationPlan:
    target_duration_sec: float
    tier_label: str
    category: str
    chapter_count: int
    avg_chapter_sec: float
    total_word_budget: int
    total_scene_count: int
    max_chapter_ram_mb: int
    estimated_total_disk_mb: int
    cpu_only_safe: bool
    max_concurrent_workers: int
    chapters: list[ChapterAllocation] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _compute_chapter_count(target_sec: float) -> int:
    if target_sec <= 45:
        return 1
    if target_sec <= 90:
        return 2
    if target_sec <= 180:
        return 3 if target_sec >= 120 else 2
    if target_sec <= 360:
        return max(3, int(round(target_sec / 90.0)))
    if target_sec <= 600:
        return max(4, int(round(target_sec / 120.0)))
    if target_sec <= 1800:
        return max(6, int(math.ceil(target_sec / 240.0)))
    # 30–60 min: 5-minute chapters (45 min -> 9, 60 min -> 12)
    return max(6, int(math.ceil(target_sec / MAX_CHAPTER_SEC)))


def _tier_label(target_sec: float) -> str:
    if target_sec <= 45:
        return "short_30s"
    if target_sec <= 180:
        return "micro_doc_1_3m"
    if target_sec <= 360:
        return "short_doc_5m"
    if target_sec <= 720:
        return "mid_doc_10m"
    if target_sec <= 1900:
        return "feature_20_30m"
    if target_sec <= 2900:
        return "longform_45m"
    return "feature_60m"


def plan_duration_allocation(
    target_duration_sec: float,
    category: str = "history",
    words_per_minute: int = DEFAULT_WORDS_PER_MINUTE,
) -> DurationPlan:
    """Allocate chapters, word budgets, scenes, and CPU-only resource envelopes."""
    if target_duration_sec < 15 or target_duration_sec > 7200:
        raise ValueError("target_duration_sec must be between 15 and 7200 seconds")

    ch_count = _compute_chapter_count(target_duration_sec)
    base_sec = target_duration_sec / ch_count
    chapters: list[ChapterAllocation] = []
    total_words = 0
    total_scenes = 0
    total_disk_mb = 0
    max_ram_mb = 0

    for i in range(ch_count):
        # Assign exact remainder to the final chapter so sums match target_duration_sec
        ch_sec = round(target_duration_sec - sum(c.target_duration_sec for c in chapters), 2) if i == ch_count - 1 else round(base_sec, 2)
        words = max(18, int(round((ch_sec / 60.0) * words_per_minute)))
        scenes = max(1, min(12, int(round(ch_sec / max(MIN_SCENE_SEC, 22.0)))))
        # Conservative CPU-only 1080p PIL + FFmpeg pipe footprint
        est_ram_mb = min(1400, 320 + int(ch_sec * 1.4))
        # ~1.0–1.5 MB/s raw+wav+tmp per chapter before cleanup
        est_disk_mb = max(8, int(round(ch_sec * 0.85)))
        total_words += words
        total_scenes += scenes
        total_disk_mb += est_disk_mb
        max_ram_mb = max(max_ram_mb, est_ram_mb)
        chapters.append(
            ChapterAllocation(
                chapter_index=i,
                chapter_id=f"c{i + 1:02d}",
                target_duration_sec=ch_sec,
                word_budget=words,
                scene_count=scenes,
                estimated_ram_mb=est_ram_mb,
                estimated_disk_mb=est_disk_mb,
            )
        )

    # Keep worker count conservative for CPU-only 4-core GitHub Actions runners
    workers = 1 if target_duration_sec <= 180 else 2

    return DurationPlan(
        target_duration_sec=round(target_duration_sec, 2),
        tier_label=_tier_label(target_duration_sec),
        category=category,
        chapter_count=ch_count,
        avg_chapter_sec=round(base_sec, 2),
        total_word_budget=total_words,
        total_scene_count=total_scenes,
        max_chapter_ram_mb=max_ram_mb,
        estimated_total_disk_mb=total_disk_mb,
        cpu_only_safe=(max_ram_mb <= 2048 and max(c.target_duration_sec for c in chapters) <= MAX_CHAPTER_SEC),
        max_concurrent_workers=workers,
        chapters=chapters,
    )
