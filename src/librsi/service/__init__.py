"""Transport-independent managed service projection."""

from .autonomous import ImprovementBinding, RegisteredImprovements
from .codec import (
    canonical_record_from_dict,
    knowledge_query_from_dict,
    knowledge_query_to_dict,
    require_json_size,
)
from .discovery import RegisteredDiscovery
from .facade import LibRSIService, ServiceRequest
from .managed import ManagedServiceRunner
from .records import (
    SERVICE_SCHEMA,
    SERVICE_SCHEMA_VERSION,
    ManagedBounds,
    ManagedExecution,
    ServiceLimits,
)
from .sessions import RegisteredSessions

__all__ = [
    "SERVICE_SCHEMA",
    "SERVICE_SCHEMA_VERSION",
    "ImprovementBinding",
    "LibRSIService",
    "ManagedBounds",
    "ManagedExecution",
    "RegisteredDiscovery",
    "ManagedServiceRunner",
    "RegisteredImprovements",
    "RegisteredSessions",
    "ServiceLimits",
    "ServiceRequest",
    "canonical_record_from_dict",
    "knowledge_query_from_dict",
    "knowledge_query_to_dict",
    "require_json_size",
]
