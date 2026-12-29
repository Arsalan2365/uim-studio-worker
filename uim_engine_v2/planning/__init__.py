"""Phase 3.8 universal topic intelligence and duration-agnostic planning."""

from .topic_engine import (
    TOPIC_CATEGORIES,
    TopicBlueprint,
    TopicCategoryProfile,
    get_category_profile,
    plan_topic_documentary,
)
from .duration_planner import (
    SUPPORTED_DURATION_TIERS_SEC,
    ChapterAllocation,
    DurationPlan,
    plan_duration_allocation,
)

__all__ = [
    "TOPIC_CATEGORIES",
    "TopicBlueprint",
    "TopicCategoryProfile",
    "get_category_profile",
    "plan_topic_documentary",
    "SUPPORTED_DURATION_TIERS_SEC",
    "ChapterAllocation",
    "DurationPlan",
    "plan_duration_allocation",
]
