"""The supply network: who supplies what, through which ports, to whom."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import networkx as nx
import yaml


@dataclass(frozen=True)
class Lane:
    index: int
    origin: str
    dest: str
    mode: str
    capacity: float
    cost: float
    days: int
    via: str | None = None


@dataclass(frozen=True)
class Disruption:
    """Ports or nodes closed, and lanes running at a fraction of capacity."""

    closed: frozenset[str] = frozenset()
    capacity_factor: dict[int, float] = field(default_factory=dict)  # lane index -> 0..1

    def capacity(self, lane: Lane) -> float:
        if lane.via in self.closed or lane.origin in self.closed or lane.dest in self.closed:
            return 0.0
        return lane.capacity * self.capacity_factor.get(lane.index, 1.0)


@dataclass
class Network:
    products: dict[str, Any]
    suppliers: dict[str, Any]
    plants: dict[str, Any]
    dcs: dict[str, Any]
    customers: dict[str, Any]
    lanes: list[Lane]

    @classmethod
    def load(cls, path: Path) -> Network:
        raw = yaml.safe_load(path.read_text())
        lanes = [
            Lane(
                i, x["from"], x["to"], x["mode"], x["capacity"], x["cost"], x["days"], x.get("via")
            )
            for i, x in enumerate(raw["lanes"])
        ]
        return cls(
            raw["products"], raw["suppliers"], raw["plants"], raw["dcs"], raw["customers"], lanes
        )

    def commodities(self, lane: Lane) -> list[str]:
        """Components flow from suppliers; finished products flow from plants onwards."""
        if lane.origin in self.suppliers:
            return list(self.suppliers[lane.origin]["supplies"])
        return list(self.products)

    def graph(self, disruption: Disruption) -> nx.DiGraph:
        g = nx.DiGraph()
        for lane in self.lanes:
            if disruption.capacity(lane) > 0:
                g.add_edge(lane.origin, lane.dest)
        return g


def cut_off(net: Network, disruption: Disruption) -> dict[str, list[str]]:
    """Customer -> products it can no longer get at all, whatever the capacity.

    A product reaches a customer if some plant that makes it can reach the customer AND
    every component in its bill of materials can reach that plant from some supplier.
    """
    g = net.graph(disruption)

    def reaches(a: str, b: str) -> bool:
        return a in g and b in g and nx.has_path(g, a, b)

    out: dict[str, list[str]] = {}
    for customer, c in net.customers.items():
        for product in c["demand"]:
            bom = net.products[product]["bom"]
            ok = any(
                product in plant["makes"]
                and reaches(name, customer)
                and all(
                    any(
                        comp in s["supplies"] and reaches(sup, name)
                        for sup, s in net.suppliers.items()
                    )
                    for comp in bom
                )
                for name, plant in net.plants.items()
            )
            if not ok:
                out.setdefault(customer, []).append(product)
    return out
