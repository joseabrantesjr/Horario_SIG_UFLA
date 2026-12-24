from __future__ import annotations
from dataclasses import dataclass, field
from typing import List, Optional, Sequence

from ..domain.models import Occurrence


@dataclass
class Result:
    ok: bool
    count: int = 0
    errors: List[str] = field(default_factory=list)
    payload: Optional[bytes] = None
    filename: str = ""
    mimetype: str = ""
    remote_ref: Optional[str] = None


class Provider:
    name = "base"
    can_delete_remote = False

    def export(self, batch_id: str, occs: Sequence[Occurrence]) -> Result:  # pragma: no cover
        raise NotImplementedError

    def delete(self, batch_id: str, occs: Sequence[Occurrence], remote_ref: Optional[str] = None) -> Result:
        return Result(ok=False, errors=["Este destino não permite exclusão remota."])
