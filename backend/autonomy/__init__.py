"""
Autonomy Package — Phase 6.
Provides Level 4 Closed-Loop Commerce Autonomy:
  - Sense -> Decide -> Act -> Verify Orchestrator
  - Sentinel Self-Healing & Anomaly Watchdog
  - Multi-Agent Commercial Swarm (Recovery, Liquidation, VIP Concierge, A2A Market Maker)
  - Autonomy Governance Tiers (1–4), Flight Recorder, and Emergency Kill Switch
"""

from backend.autonomy.sentinel import SentinelWatchdog, SentinelReport
from backend.autonomy.swarm import SwarmCoordinator, SwarmMission
from backend.autonomy.governance import GovernanceEngine, AutonomyStatus
from backend.autonomy.orchestrator import AutonomyOrchestrator, AutonomyCycleReport

__all__ = [
    "SentinelWatchdog",
    "SentinelReport",
    "SwarmCoordinator",
    "SwarmMission",
    "GovernanceEngine",
    "AutonomyStatus",
    "AutonomyOrchestrator",
    "AutonomyCycleReport",
]
