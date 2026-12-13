class RSITransitionError(RuntimeError):
    """A requested improvement transition violates a safety invariant."""


class RSICapabilityError(RuntimeError):
    """Capability resolution or execution violated the dispatch contract."""


class MeasurementStorageError(RuntimeError):
    """A measurement could not be read or made durable. Its outcome is unknown."""
