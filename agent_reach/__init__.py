# -*- coding: utf-8 -*-
"""agent_reach — safe, local-first internet access for AI agents.

Reads public web content without login cookies, browser-session bridging,
or third-party data services. Content is fetched directly from the source.
"""

__version__ = "1.0.0"
__author__ = "MUZI-LI"

from agent_reach.core import AgentReach

__all__ = ["AgentReach"]
