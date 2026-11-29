"""
Commerce Intelligence Layer
backend/intelligence/__init__.py

Public API for the deterministic commerce parser, Phase 2B context layer,
and Phase 2C three-tier CIM pipeline.
"""
from backend.intelligence.parser import CommerceParser, ParseResult
from backend.intelligence.intent import IntentClassifier, Intent, IntentMatch
from backend.intelligence.entities import EntityExtractor, Entities
from backend.intelligence.retrieval import CatalogRetriever
# Phase 2B
from backend.intelligence.context import ConversationContext, NegotiationState, get_context
from backend.intelligence.resolver import ReferenceResolver, get_resolver
from backend.intelligence.router import decide_routing, Routing, RoutingDecision
from backend.intelligence.response_templates import (
    do_nothing_reply, clarify_which_product, clarify_no_product_context,
    clarify_discount_no_product, clarify_intent,
)
# Phase 2C
from backend.intelligence.cim_pipeline import CIMPipeline, CIMParseResult
from backend.intelligence.ml_classifier import MLIntentClassifier, build_context_input
from backend.intelligence.semantic_classifier import SemanticIntentClassifier

__all__ = [
    "CommerceParser", "ParseResult",
    "IntentClassifier", "Intent", "IntentMatch",
    "EntityExtractor", "Entities",
    "CatalogRetriever",
    # Phase 2B
    "ConversationContext", "NegotiationState", "get_context",
    "ReferenceResolver", "get_resolver",
    "decide_routing", "Routing", "RoutingDecision",
    "do_nothing_reply", "clarify_which_product", "clarify_no_product_context",
    "clarify_discount_no_product", "clarify_intent",
    # Phase 2C
    "CIMPipeline", "CIMParseResult",
    "MLIntentClassifier", "build_context_input",
    "SemanticIntentClassifier",
]

# Singleton parser — instantiated once at module level for use across requests.
_default_parser: CommerceParser | None = None


def get_parser(known_products: list[tuple[str, int]] | None = None) -> CommerceParser:
    """Return the module-level singleton parser.

    If known_products is provided (list of (name, id) tuples from the DB),
    loads them into the entity extractor for name→ID resolution.
    On subsequent calls without known_products, returns the cached singleton.
    """
    global _default_parser
    if _default_parser is None:
        _default_parser = CommerceParser()
    if known_products:
        _default_parser._extractor.load_products(known_products)
    return _default_parser
