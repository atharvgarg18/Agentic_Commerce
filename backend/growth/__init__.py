"""
Growth Intelligence package — Phase 4.
Provides profit-aware Next Best Action (NBA) optimization, predictive RFM cohorts,
autonomous growth trigger detection, inventory yield matrices, and campaign simulation.
"""

from backend.growth.nba_engine import NBAEngine, NBAEvaluation, ActionCandidate
from backend.growth.cohort_engine import CohortEngine, CustomerCohortProfile
from backend.growth.growth_detector import GrowthTriggerDetector, GrowthOpportunity
from backend.growth.inventory_yield import InventoryYieldEngine, ProductYieldProfile
from backend.growth.campaign_simulator import (
    CampaignSimulator,
    CampaignSimulationInput,
    CampaignSimulationResult,
)

__all__ = [
    "NBAEngine",
    "NBAEvaluation",
    "ActionCandidate",
    "CohortEngine",
    "CustomerCohortProfile",
    "GrowthTriggerDetector",
    "GrowthOpportunity",
    "InventoryYieldEngine",
    "ProductYieldProfile",
    "CampaignSimulator",
    "CampaignSimulationInput",
    "CampaignSimulationResult",
]
