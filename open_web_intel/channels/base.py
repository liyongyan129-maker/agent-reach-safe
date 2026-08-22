# -*- coding: utf-8 -*-
"""Base class shared by every channel adapter.

A channel models one public source (YouTube, GitHub, RSS, ...) and answers two
questions for the installer and the doctor:

  - ``can_handle(url)`` — does this URL belong to this channel?
  - ``check(config)``   — is the upstream tool healthy right now?

After installation the agent calls the upstream tool directly; this package is
an installer + health checker + router, never a wrapper.

Backend routing
---------------
``backends`` is an ordered candidate list: index 0 is preferred. Reordering the
list (or a user override) switches the serving backend without rewriting code.
``check()`` must set ``active_backend`` to the backend actually serving the
channel right now, or ``None`` when nothing is provably usable. A binary merely
existing on PATH is not proof of health — a stale venv shim passes
``shutil.which`` but cannot execute, so channels probe a real command before
claiming a backend active (see :mod:`open_web_intel.probe`).
"""

from abc import ABC, abstractmethod
from typing import List, Optional, Tuple


class Channel(ABC):
    """Base class for all channel adapters."""

    name: str = ""                 # stable registry key, e.g. "youtube"
    description: str = ""          # human label shown by doctor
    backends: List[str] = []       # ordered candidates — backends[0] preferred
    tier: int = 0                  # 0 = zero-config, 1 = needs free key, 2 = manual

    #: Backend currently serving this channel; set by check(), None = unavailable.
    active_backend: Optional[str] = None

    @abstractmethod
    def can_handle(self, url: str) -> bool:
        """Return True when this channel can handle *url*."""

    def ordered_backends(self, config=None) -> List[str]:
        """Candidate backends in probe order, honouring a user override.

        Config key ``<channel>_backend`` (env ``<CHANNEL>_BACKEND``) promotes the
        named backend to the front. Unknown values are ignored so a stale
        override can never hide a working backend.
        """
        candidates = list(self.backends)
        override = config.get(f"{self.name}_backend") if config else None
        if override:
            for index, backend in enumerate(candidates):
                if backend == override or backend.startswith(override):
                    candidates.insert(0, candidates.pop(index))
                    break
        return candidates

    def check(self, config=None) -> Tuple[str, str]:
        """Probe this channel and return ``(status, message)``.

        *status* is one of ``ok`` / ``warn`` / ``off`` / ``error``. Subclasses
        with an external backend must really probe it and set
        ``self.active_backend``.
        """
        self.active_backend = self.backends[0] if self.backends else "内置"
        return "ok", "、".join(self.backends) if self.backends else "内置"
