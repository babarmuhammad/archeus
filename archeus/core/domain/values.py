"""Small value types and the closed vocabularies entities are validated against."""

import math
from dataclasses import dataclass


def finite_number(v):
    """A real finite number; a bool is not one, and an int past float range is not one
    (math.isfinite raises OverflowError on it)."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return False
    try:
        return math.isfinite(v)
    except OverflowError:
        return False


@dataclass(frozen=True)
class Ref:
    """A typed reference to any addressable object: `{kind, id}`."""
    kind: str
    id: str

    def __post_init__(self):
        if not (isinstance(self.kind, str) and self.kind and isinstance(self.id, str) and self.id):
            raise ValueError('Ref needs a non-empty kind and id: %r' % (self,))

    @classmethod
    def from_wire(cls, wire):
        try:
            return cls(**wire)
        except TypeError:
            raise ValueError('a reference is {kind, id}: %r' % (wire,)) from None


#: Principal kind -> the scopes it may hold (domain-model §3.3). A brain can
#: propose and never approve; an execution cannot create missions.
PRINCIPAL_SCOPES = {
    'user_device': ('observe', 'control', 'approve', 'admin'),
    'brain': ('propose',),
    'execution': ('report', 'checkpoint', 'request_approval'),
    'automation': ('create_mission',),
    'node': ('node_report',),
    'system': ('system',),
}

SOURCE_KINDS = ('user', 'brain', 'execution', 'inspection', 'import', 'automation', 'legacy',
                'review')
ORIGINS = ('explicit', 'inferred')
