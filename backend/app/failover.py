"""Deterministic, in-memory simulation; never calls cloud APIs."""
from dataclasses import dataclass, field
from datetime import datetime, timezone

@dataclass
class Failover:
    priority: tuple = ("aws", "azure", "gcp")
    threshold: int = 3
    active: str | None = "aws"
    health: dict = field(default_factory=lambda: dict.fromkeys(("aws","azure","gcp"),True))
    data_ready: dict = field(default_factory=lambda: dict.fromkeys(("aws","azure","gcp"),True))
    failures: dict = field(default_factory=lambda: dict.fromkeys(("aws","azure","gcp"),0))
    events: list = field(default_factory=list)
    def event(self, action, **details):
        self.events.append({"at":datetime.now(timezone.utc).isoformat(),"event":action,**details})
    def eligible(self, cloud):
        return self.health[cloud] and self.data_ready[cloud] and self.failures[cloud] == 0
    def update(self, cloud, healthy, data_ready=True):
        self.health[cloud] = healthy
        self.data_ready[cloud] = data_ready
        self.failures[cloud] = 0 if healthy else self.failures[cloud] + 1
        self.event("probe",cloud=cloud,healthy=healthy,data_ready=data_ready)
        if self.active is not None and (self.failures[self.active] >= self.threshold or not self.data_ready[self.active]):
            old = self.active
            self.active = None
            self.event("simulated_writer_fenced",cloud=old)
        if self.active is None:
            target = next((c for c in self.priority if self.eligible(c)),None)
            if target:
                self.active = target
                self.event("simulated_promotion_and_route",cloud=target)
        return self.snapshot()
    def failback(self, cloud):
        if not self.eligible(cloud):
            raise ValueError("Destination has not passed readiness.")
        if self.active != cloud:
            self.event("simulated_writer_fenced",cloud=self.active)
            self.active = cloud
            self.event("approved_simulated_failback",cloud=cloud)
        return self.snapshot()
    def snapshot(self):
        return {"mode":"simulation","active":self.active,"threshold":self.threshold,
                "pools":[{"cloud":c,"healthy":self.health[c],"data_ready":self.data_ready[c],"consecutive_failures":self.failures[c],"writer":c==self.active} for c in self.priority],
                "events":self.events[-50:]}
