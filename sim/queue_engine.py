"""Deterministic discrete-event queueing simulator for QueueLab.science.

Compares four real-world queueing policies under Common Random Numbers (CRN):
  1. single_fifo       — Single snake-line queue feeding c servers (M/G/c).
  2. parallel_shortest — c parallel queues; arrivals join shortest line (JSQ),
                         with optional jockeying between lines.
  3. parallel_random   — c parallel queues; arrivals pick a line at random,
                         with optional jockeying between lines.
  4. priority_triage   — Single queue with non-preemptive priority triage
                         (e.g. hospital ER urgent vs. standard patients).

Uses Python standard library only for zero-dependency offline reproducibility.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
import heapq
import math
import random
from typing import Dict, List, Optional, Tuple

POLICIES: Tuple[str, ...] = (
    "single_fifo",
    "parallel_shortest",
    "parallel_random",
    "priority_triage",
)


@dataclass(frozen=True)
class SimConfig:
    """Configuration for a single discrete-event queueing simulation run."""

    policy: str = "single_fifo"
    num_servers: int = 4
    arrival_rate: float = 3.4  # customers per minute (lambda)
    service_rate: float = 1.0  # customers per minute per server (mu)
    service_dist: str = "exponential"  # "exponential" or "lognormal"
    service_cv: float = 1.0  # coefficient of variation (used for lognormal)
    balking_threshold: Optional[int] = None  # max total waiting customers before balking
    jockeying: bool = False  # allow switching to a shorter line in parallel policies
    priority_fraction: float = 0.20  # fraction of urgent customers in priority_triage
    horizon: float = 480.0  # arrival window in minutes (default: 8 hours)
    warmup: float = 60.0  # transient warm-up period excluded from metrics
    drain: bool = True  # finish serving customers who arrived before horizon
    seed: int = 42
    collect_wait_times: bool = False  # attach raw wait times for histograms

    def __post_init__(self) -> None:
        if self.policy not in POLICIES:
            raise ValueError(f"Unknown policy '{self.policy}'. Must be one of {POLICIES}.")
        if self.num_servers < 1:
            raise ValueError("num_servers must be >= 1.")
        if self.arrival_rate <= 0.0:
            raise ValueError("arrival_rate must be > 0.")
        if self.service_rate <= 0.0:
            raise ValueError("service_rate must be > 0.")
        if self.service_dist not in ("exponential", "lognormal"):
            raise ValueError("service_dist must be 'exponential' or 'lognormal'.")
        if self.service_cv <= 0.0:
            raise ValueError("service_cv must be > 0.")
        if self.balking_threshold is not None and self.balking_threshold < 0:
            raise ValueError("balking_threshold must be >= 0 or None.")
        if not (0.0 <= self.priority_fraction <= 1.0):
            raise ValueError("priority_fraction must be in [0.0, 1.0].")
        if self.horizon <= 0.0:
            raise ValueError("horizon must be > 0.")
        if self.warmup < 0.0 or self.warmup >= self.horizon:
            raise ValueError("warmup must satisfy 0 <= warmup < horizon.")

    @property
    def offered_load(self) -> float:
        """Traffic intensity rho = lambda / (c * mu)."""
        return self.arrival_rate / (self.num_servers * self.service_rate)


@dataclass
class _Customer:
    cid: int
    arrival_time: float
    service_time: float
    is_priority: bool
    random_lane: int
    counted: bool  # True if arrival_time >= warmup
    start_time: Optional[float] = None
    end_time: Optional[float] = None


@dataclass
class SimResult:
    """Summary metrics from one simulation run."""

    policy: str
    seed: int
    arrivals: int
    served: int
    balked: int
    jockeyed: int
    in_system_at_end: int
    mean_wait: float
    median_wait: float
    p95_wait: float
    p99_wait: float
    max_wait: float
    mean_system_time: float
    throughput_per_hour: float
    utilization: float
    balk_rate: float
    jains_fairness_index: float
    overtake_rate: float
    priority_mean_wait: Optional[float] = None
    standard_mean_wait: Optional[float] = None
    wait_times: List[float] = field(default_factory=list)

    def to_dict(self) -> Dict[str, object]:
        data: Dict[str, object] = {
            "policy": self.policy,
            "seed": self.seed,
            "arrivals": self.arrivals,
            "served": self.served,
            "balked": self.balked,
            "jockeyed": self.jockeyed,
            "in_system_at_end": self.in_system_at_end,
            "mean_wait": round(self.mean_wait, 6),
            "median_wait": round(self.median_wait, 6),
            "p95_wait": round(self.p95_wait, 6),
            "p99_wait": round(self.p99_wait, 6),
            "max_wait": round(self.max_wait, 6),
            "mean_system_time": round(self.mean_system_time, 6),
            "throughput_per_hour": round(self.throughput_per_hour, 6),
            "utilization": round(self.utilization, 6),
            "balk_rate": round(self.balk_rate, 6),
            "jains_fairness_index": round(self.jains_fairness_index, 6),
            "overtake_rate": round(self.overtake_rate, 6),
        }
        if self.priority_mean_wait is not None:
            data["priority_mean_wait"] = round(self.priority_mean_wait, 6)
        if self.standard_mean_wait is not None:
            data["standard_mean_wait"] = round(self.standard_mean_wait, 6)
        return data


def _sample_service_time(rng: random.Random, config: SimConfig) -> float:
    mean_service = 1.0 / config.service_rate
    if config.service_dist == "exponential":
        return rng.expovariate(config.service_rate)
    # Lognormal with exact mean = 1 / service_rate and CV = service_cv
    sigma_sq = math.log(1.0 + config.service_cv * config.service_cv)
    sigma = math.sqrt(sigma_sq)
    mu = math.log(mean_service) - 0.5 * sigma_sq
    return rng.lognormvariate(mu, sigma)


def _generate_customers(config: SimConfig) -> List[_Customer]:
    """Generate a policy-independent customer arrival stream (Common Random Numbers)."""
    rng = random.Random(config.seed)
    customers: List[_Customer] = []
    t = 0.0
    cid = 0
    while True:
        t += rng.expovariate(config.arrival_rate)
        if t > config.horizon:
            break
        service_time = _sample_service_time(rng, config)
        is_priority = rng.random() < config.priority_fraction
        random_lane = rng.randrange(config.num_servers)
        customers.append(
            _Customer(
                cid=cid,
                arrival_time=t,
                service_time=service_time,
                is_priority=is_priority,
                random_lane=random_lane,
                counted=(t >= config.warmup),
            )
        )
        cid += 1
    return customers


def compute_quantile(sorted_vals: List[float], q: float) -> float:
    """Linear-interpolation quantile on an already-sorted list."""
    n = len(sorted_vals)
    if n == 0:
        return 0.0
    if n == 1:
        return sorted_vals[0]
    pos = q * (n - 1)
    lo = int(math.floor(pos))
    hi = min(lo + 1, n - 1)
    frac = pos - lo
    return sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac


def compute_jains_fairness(values: List[float]) -> float:
    """Jain's Fairness Index: (sum x)^2 / (n * sum x^2).

    Returns 1.0 when all values are equal (including all zeros).
    """
    n = len(values)
    if n == 0:
        return 1.0
    total = sum(values)
    if total == 0.0:
        return 1.0
    sq_total = sum(v * v for v in values)
    if sq_total == 0.0:
        return 1.0
    return (total * total) / (n * sq_total)


def compute_overtake_rate(served_customers: List[_Customer]) -> float:
    """Fraction of served customers overtaken by at least one later arrival.

    Customer i is overtaken iff there exists j with arrival_j > arrival_i
    and start_j < start_i. Computed in O(N) via reverse suffix minimum.
    """
    if len(served_customers) <= 1:
        return 0.0
    ordered = sorted(served_customers, key=lambda c: c.arrival_time)
    min_start_after = float("inf")
    overtaken = 0
    for cust in reversed(ordered):
        assert cust.start_time is not None
        if cust.start_time > min_start_after + 1e-12:
            overtaken += 1
        if cust.start_time < min_start_after:
            min_start_after = cust.start_time
    return overtaken / len(ordered)


def run_simulation(config: SimConfig) -> SimResult:
    """Run a single deterministic discrete-event simulation."""
    customers = _generate_customers(config)
    c = config.num_servers
    policy = config.policy

    # Server states: None if idle, else _Customer currently in service
    server_busy: List[Optional[_Customer]] = [None] * c
    # Busy time accumulated within [warmup, horizon] for utilization calculation
    busy_time_in_window = 0.0

    # Queues
    shared_queue: deque[_Customer] = deque()
    urgent_queue: deque[_Customer] = deque()
    standard_queue: deque[_Customer] = deque()
    lane_queues: List[deque[_Customer]] = [deque() for _ in range(c)]

    # Event heap: (time, type_order, seq, payload)
    # type_order: 0 = departure, 1 = arrival
    events: List[Tuple[float, int, int, object]] = []
    seq = 0
    for cust in customers:
        heapq.heappush(events, (cust.arrival_time, 1, seq, cust))
        seq += 1

    arrivals_counted = 0
    balked_counted = 0
    jockeyed_counted = 0
    served_counted: List[_Customer] = []

    def total_waiting() -> int:
        if policy == "single_fifo":
            return len(shared_queue)
        if policy == "priority_triage":
            return len(urgent_queue) + len(standard_queue)
        return sum(len(q) for q in lane_queues)

    def start_service(server_idx: int, cust: _Customer, now: float) -> None:
        nonlocal seq, busy_time_in_window
        cust.start_time = now
        cust.end_time = now + cust.service_time
        server_busy[server_idx] = cust

        # Track overlap of [now, cust.end_time] with [warmup, horizon]
        overlap_start = max(now, config.warmup)
        overlap_end = min(cust.end_time, config.horizon)
        if overlap_end > overlap_start:
            busy_time_in_window += overlap_end - overlap_start

        heapq.heappush(events, (cust.end_time, 0, seq, server_idx))
        seq += 1

    def choose_idle_server() -> Optional[int]:
        for idx in range(c):
            if server_busy[idx] is None:
                return idx
        return None

    def perform_jockeying(target_lane: int) -> None:
        nonlocal jockeyed_counted
        if not config.jockeying or policy not in ("parallel_shortest", "parallel_random"):
            return
        # Find the longest other lane; if it has at least 2 more waiting customers,
        # the customer at the tail of that lane switches to target_lane.
        while True:
            target_len = len(lane_queues[target_lane])
            longest_lane = -1
            longest_len = target_len + 1  # must be strictly >= target_len + 2
            for idx in range(c):
                if idx == target_lane:
                    continue
                if len(lane_queues[idx]) > longest_len:
                    longest_len = len(lane_queues[idx])
                    longest_lane = idx
            if longest_lane == -1:
                break
            mover = lane_queues[longest_lane].pop()
            lane_queues[target_lane].append(mover)
            if mover.counted:
                jockeyed_counted += 1

    while events:
        now, event_type, _, payload = heapq.heappop(events)
        if not config.drain and now > config.horizon:
            break

        if event_type == 0:
            # Departure from server_idx
            server_idx = int(payload)  # type: ignore[arg-type]
            finished = server_busy[server_idx]
            server_busy[server_idx] = None
            if finished is not None and finished.counted:
                served_counted.append(finished)

            # Pull next waiting customer according to policy
            if policy == "single_fifo":
                if shared_queue:
                    nxt = shared_queue.popleft()
                    start_service(server_idx, nxt, now)
            elif policy == "priority_triage":
                if urgent_queue:
                    nxt = urgent_queue.popleft()
                    start_service(server_idx, nxt, now)
                elif standard_queue:
                    nxt = standard_queue.popleft()
                    start_service(server_idx, nxt, now)
            else:
                # Parallel policies
                if lane_queues[server_idx]:
                    nxt = lane_queues[server_idx].popleft()
                    start_service(server_idx, nxt, now)
                    perform_jockeying(server_idx)
                elif config.jockeying:
                    # Server is now completely idle; pull tail from longest waiting line
                    longest_lane = -1
                    longest_len = 0
                    for idx in range(c):
                        if len(lane_queues[idx]) > longest_len:
                            longest_len = len(lane_queues[idx])
                            longest_lane = idx
                    if longest_lane != -1:
                        mover = lane_queues[longest_lane].pop()
                        if mover.counted:
                            jockeyed_counted += 1
                        start_service(server_idx, mover, now)

        else:
            # Arrival event
            cust: _Customer = payload  # type: ignore[assignment]
            if cust.counted:
                arrivals_counted += 1

            def should_balk() -> bool:
                return (
                    config.balking_threshold is not None
                    and total_waiting() >= config.balking_threshold
                )

            if policy == "single_fifo":
                idle = choose_idle_server()
                if idle is not None:
                    start_service(idle, cust, now)
                elif should_balk():
                    if cust.counted:
                        balked_counted += 1
                else:
                    shared_queue.append(cust)

            elif policy == "priority_triage":
                idle = choose_idle_server()
                if idle is not None:
                    start_service(idle, cust, now)
                elif should_balk():
                    if cust.counted:
                        balked_counted += 1
                else:
                    if cust.is_priority:
                        urgent_queue.append(cust)
                    else:
                        standard_queue.append(cust)

            elif policy == "parallel_shortest":
                # Choose lane with smallest total occupancy (in-service + waiting)
                best_lane = min(
                    range(c),
                    key=lambda idx: (
                        (1 if server_busy[idx] is not None else 0) + len(lane_queues[idx]),
                        idx,
                    ),
                )
                if server_busy[best_lane] is None:
                    start_service(best_lane, cust, now)
                elif should_balk():
                    if cust.counted:
                        balked_counted += 1
                else:
                    lane_queues[best_lane].append(cust)

            elif policy == "parallel_random":
                lane = cust.random_lane
                if server_busy[lane] is None:
                    start_service(lane, cust, now)
                elif should_balk():
                    if cust.counted:
                        balked_counted += 1
                else:
                    lane_queues[lane].append(cust)

    # Count any counted customers still in system if drain=False
    in_system = 0
    for s in server_busy:
        if s is not None and s.counted:
            in_system += 1
    for q in (shared_queue, urgent_queue, standard_queue, *lane_queues):
        for cust in q:
            if cust.counted:
                in_system += 1

    waits = sorted(
        (cust.start_time - cust.arrival_time)
        for cust in served_counted
        if cust.start_time is not None
    )
    system_times = [
        (cust.end_time - cust.arrival_time)
        for cust in served_counted
        if cust.end_time is not None
    ]

    n_served = len(served_counted)
    mean_wait = (sum(waits) / n_served) if n_served else 0.0
    median_wait = compute_quantile(waits, 0.50)
    p95_wait = compute_quantile(waits, 0.95)
    p99_wait = compute_quantile(waits, 0.99)
    max_wait = waits[-1] if waits else 0.0
    mean_sys = (sum(system_times) / n_served) if n_served else 0.0

    obs_window_min = config.horizon - config.warmup
    throughput_per_hour = (n_served / obs_window_min) * 60.0 if obs_window_min > 0 else 0.0
    utilization = (
        busy_time_in_window / (c * obs_window_min) if obs_window_min > 0 else 0.0
    )
    balk_rate = (balked_counted / arrivals_counted) if arrivals_counted > 0 else 0.0
    jains = compute_jains_fairness(waits)
    overtake = compute_overtake_rate(served_counted)

    priority_mean: Optional[float] = None
    standard_mean: Optional[float] = None
    if policy == "priority_triage":
        p_waits = [
            cust.start_time - cust.arrival_time
            for cust in served_counted
            if cust.is_priority and cust.start_time is not None
        ]
        s_waits = [
            cust.start_time - cust.arrival_time
            for cust in served_counted
            if not cust.is_priority and cust.start_time is not None
        ]
        priority_mean = (sum(p_waits) / len(p_waits)) if p_waits else 0.0
        standard_mean = (sum(s_waits) / len(s_waits)) if s_waits else 0.0

    return SimResult(
        policy=policy,
        seed=config.seed,
        arrivals=arrivals_counted,
        served=n_served,
        balked=balked_counted,
        jockeyed=jockeyed_counted,
        in_system_at_end=in_system,
        mean_wait=mean_wait,
        median_wait=median_wait,
        p95_wait=p95_wait,
        p99_wait=p99_wait,
        max_wait=max_wait,
        mean_system_time=mean_sys,
        throughput_per_hour=throughput_per_hour,
        utilization=utilization,
        balk_rate=balk_rate,
        jains_fairness_index=jains,
        overtake_rate=overtake,
        priority_mean_wait=priority_mean,
        standard_mean_wait=standard_mean,
        wait_times=waits if config.collect_wait_times else [],
    )
