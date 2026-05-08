"""
Custom Prometheus Metrics Collectors

This module defines and manages all custom metrics exposed by the exporter.
Metrics include HTTP request counters, latency histograms, business KPIs,
and infrastructure health indicators.

All metrics follow Prometheus naming conventions:
    - Use snake_case
    - Prefix with application name
    - Include unit suffixes (_bytes, _seconds, _total)
"""

import random
import logging
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass, field

from prometheus_client import (
    Counter,
    Histogram,
    Gauge,
    Info,
    Enum,
    CollectorRegistry,
)

logger = logging.getLogger(__name__)


@dataclass
class MetricConfig:
    """Configuration for a single metric endpoint simulation."""
    path: str
    methods: List[str] = field(default_factory=lambda: ["GET", "POST"])
    error_rate: float = 0.05  # 5% default error rate
    latency_base_ms: float = 50.0
    latency_p99_ms: float = 500.0


class ApplicationMetricsCollector:
    """
    Collects and exposes application-level metrics for Prometheus scraping.

    This class manages all custom metrics including request counters,
    latency histograms, business KPIs, and health indicators.

    In simulation mode, it generates realistic metric data to demonstrate
    the monitoring stack without requiring a real application.

    Attributes:
        namespace: Metric namespace prefix (e.g., 'app')
        registry: Prometheus CollectorRegistry instance
        simulation_mode: Whether to auto-generate simulated metrics
        endpoints: List of simulated endpoint configurations
    """

    # Standard HTTP status codes for simulation
    HTTP_STATUSES: List[str] = ["200", "201", "204", "400", "401", "403", "404", "500", "502", "503"]

    # Standard HTTP methods
    HTTP_METHODS: List[str] = ["GET", "POST", "PUT", "DELETE", "PATCH"]

    # Simulated API endpoints
    DEFAULT_ENDPOINTS: List[MetricConfig] = [
        MetricConfig(path="/api/v1/users", methods=["GET", "POST"], error_rate=0.02),
        MetricConfig(path="/api/v1/users/:id", methods=["GET", "PUT", "DELETE"], error_rate=0.03),
        MetricConfig(path="/api/v1/products", methods=["GET", "POST"], error_rate=0.01),
        MetricConfig(path="/api/v1/orders", methods=["GET", "POST"], error_rate=0.04),
        MetricConfig(path="/api/v1/auth/login", methods=["POST"], error_rate=0.08),
        MetricConfig(path="/health", methods=["GET"], error_rate=0.0, latency_base_ms=5.0),
        MetricConfig(path="/api/v1/search", methods=["GET"], error_rate=0.02, latency_base_ms=100.0, latency_p99_ms=2000.0),
        MetricConfig(path="/api/v1/webhooks", methods=["POST"], error_rate=0.06, latency_base_ms=30.0),
    ]

    def __init__(
        self,
        namespace: str = "app",
        registry: Optional[CollectorRegistry] = None,
        simulation_mode: bool = True,
    ) -> None:
        """
        Initialize the metrics collector.

        Args:
            namespace: Prefix for all metric names (e.g., 'app_requests_total')
            registry: Optional Prometheus registry; creates default if None
            simulation_mode: Enable automatic metric value generation
        """
        self.namespace = namespace
        self.registry = registry or CollectorRegistry()
        self.simulation_mode = simulation_mode
        self.endpoints = self.DEFAULT_ENDPOINTS.copy()

        # Track simulated state
        self._request_count = 0
        self._active_users = random.randint(100, 500)
        self._db_pool_size = 50
        self._db_pool_used = random.randint(5, 30)

        self._initialize_metrics()
        logger.info(
            "ApplicationMetricsCollector initialized "
            f"(namespace={namespace}, simulation={simulation_mode})"
        )

    def _initialize_metrics(self) -> None:
        """Create and register all Prometheus metrics."""
        # --- Request metrics ---
        self.request_counter = Counter(
            f"{self.namespace}_requests_total",
            "Total number of HTTP requests received",
            ["method", "status", "endpoint"],
            registry=self.registry,
        )

        self.request_duration = Histogram(
            f"{self.namespace}_request_duration_seconds",
            "HTTP request latency in seconds",
            ["method", "status", "endpoint"],
            buckets=[
                0.005, 0.01, 0.025, 0.05, 0.075,
                0.1, 0.25, 0.5, 0.75, 1.0,
                2.5, 5.0, 7.5, 10.0,
            ],
            registry=self.registry,
        )

        self.request_size = Histogram(
            f"{self.namespace}_request_size_bytes",
            "HTTP request body size in bytes",
            ["method", "endpoint"],
            buckets=[100, 500, 1000, 5000, 10000, 50000, 100000],
            registry=self.registry,
        )

        self.response_size = Histogram(
            f"{self.namespace}_response_size_bytes",
            "HTTP response body size in bytes",
            ["method", "status", "endpoint"],
            buckets=[100, 500, 1000, 5000, 10000, 50000, 100000],
            registry=self.registry,
        )

        # --- Business metrics ---
        self.active_users = Gauge(
            f"{self.namespace}_active_users",
            "Number of currently active users",
            registry=self.registry,
        )

        self.total_signups = Counter(
            f"{self.namespace}_signups_total",
            "Total number of user signups",
            ["source"],
            registry=self.registry,
        )

        self.orders_total = Counter(
            f"{self.namespace}_orders_total",
            "Total number of orders placed",
            ["status", "region"],
            registry=self.registry,
        )

        self.revenue = Counter(
            f"{self.namespace}_revenue_total",
            "Total revenue in USD cents",
            ["currency"],
            registry=self.registry,
        )

        # --- Infrastructure metrics ---
        self.db_pool_usage = Gauge(
            f"{self.namespace}_database_connection_pool_usage_ratio",
            "Ratio of database connections in use (0.0 - 1.0)",
            registry=self.registry,
        )

        self.cache_hit_ratio = Gauge(
            f"{self.namespace}_cache_hit_ratio",
            "Cache hit ratio (0.0 - 1.0)",
            ["cache_name"],
            registry=self.registry,
        )

        self.queue_depth = Gauge(
            f"{self.namespace}_queue_depth",
            "Current depth of processing queues",
            ["queue_name"],
            registry=self.registry,
        )

        # --- Health and info ---
        self.app_info = Info(
            f"{self.namespace}_info",
            "Application build and version information",
            registry=self.registry,
        )

        self.health_status = Enum(
            f"{self.namespace}_health_status",
            "Current health status of the application",
            states=["healthy", "degraded", "unhealthy"],
            registry=self.registry,
        )

        # Set static info
        self.app_info.info({
            "version": "1.0.0",
            "build_date": "2024-01-15",
            "environment": "production",
        })
        self.health_status.state("healthy")

        logger.debug("All metrics registered successfully")

    def record_request(
        self,
        method: str,
        status: str,
        endpoint: str,
        duration_seconds: float,
        request_size_bytes: int = 0,
        response_size_bytes: int = 0,
    ) -> None:
        """
        Record a single HTTP request with all associated metrics.

        Args:
            method: HTTP method (GET, POST, etc.)
            status: HTTP status code as string
            endpoint: Request path/endpoint
            duration_seconds: Request processing time in seconds
            request_size_bytes: Size of request body
            response_size_bytes: Size of response body
        """
        labels = {"method": method, "status": status, "endpoint": endpoint}
        self.request_counter.labels(**labels).inc()
        self.request_duration.labels(**labels).observe(duration_seconds)

        if request_size_bytes > 0:
            self.request_size.labels(method=method, endpoint=endpoint).observe(request_size_bytes)
        if response_size_bytes > 0:
            self.response_size.labels(**labels).observe(response_size_bytes)

        self._request_count += 1

    def simulate_request_batch(self, count: int = 10) -> None:
        """
        Simulate a batch of HTTP requests with realistic distributions.

        Generates request metrics with natural variation in latency
        and occasional errors based on configured error rates.

        Args:
            count: Number of simulated requests to generate
        """
        for _ in range(count):
            endpoint_cfg = random.choice(self.endpoints)
            method = random.choice(endpoint_cfg.methods)

            # Determine if this request errors based on endpoint error rate
            is_error = random.random() < endpoint_cfg.error_rate

            if is_error:
                status = random.choice(["500", "502", "503", "504"])
            else:
                # Weighted toward success codes
                weights = [0.6, 0.2, 0.1, 0.1] if method == "GET" else [0.7, 0.2, 0.1]
                choices = ["200", "201", "204", "404"][:len(weights)]
                status = random.choices(choices, weights=weights)[0]

            # Generate realistic latency with tail distribution
            base_latency = endpoint_cfg.latency_base_ms / 1000.0
            if random.random() < 0.01:  # 1% tail latency
                duration = random.uniform(
                    endpoint_cfg.latency_p99_ms / 1000.0,
                    endpoint_cfg.latency_p99_ms * 2 / 1000.0,
                )
            else:
                duration = random.expovariate(1.0 / base_latency)
                duration = min(duration, endpoint_cfg.latency_p99_ms / 1000.0)

            request_size = random.randint(100, 10000)
            response_size = random.randint(200, 50000)

            self.record_request(
                method=method,
                status=status,
                endpoint=endpoint_cfg.path,
                duration_seconds=duration,
                request_size_bytes=request_size,
                response_size_bytes=response_size,
            )

    def update_gauges(self) -> None:
        """
        Update all Gauge metrics with current values.
        In simulation mode, generates realistic fluctuating values.
        """
        if not self.simulation_mode:
            return

        # Simulate active users with diurnal pattern
        hour = __import__("datetime").datetime.now().hour
        base_users = 200 + 150 * __import__("math").sin(
            (hour - 6) * __import__("math").pi / 12
        )
        self._active_users = max(50, int(
            base_users + random.gauss(0, 30)
        ))
        self.active_users.set(self._active_users)

        # Simulate DB pool usage
        self._db_pool_used = max(1, min(
            self._db_pool_size,
            self._db_pool_used + random.randint(-3, 3)
        ))
        self.db_pool_usage.set(self._db_pool_used / self._db_pool_size)

        # Simulate cache hit ratios
        self.cache_hit_ratio.labels(cache_name="redis_main").set(
            random.gauss(0.85, 0.05)
        )
        self.cache_hit_ratio.labels(cache_name="cdn").set(
            random.gauss(0.92, 0.03)
        )

        # Simulate queue depths
        self.queue_depth.labels(queue_name="email").set(
            max(0, int(random.gauss(20, 10)))
        )
        self.queue_depth.labels(queue_name="webhook").set(
            max(0, int(random.gauss(50, 20)))
        )
        self.queue_depth.labels(queue_name="reporting").set(
            max(0, int(random.gauss(5, 3)))
        )

    def simulate_business_events(self, count: int = 3) -> None:
        """
        Simulate business-level events like signups and orders.

        Args:
            count: Number of events to simulate per category
        """
        for _ in range(count):
            # Random signups
            if random.random() < 0.3:
                source = random.choice(["organic", "referral", "ads", "direct"])
                self.total_signups.labels(source=source).inc()

            # Random orders
            if random.random() < 0.4:
                status = random.choice(["completed", "pending", "cancelled"])
                region = random.choice(["us-east", "us-west", "eu-central", "ap-south"])
                self.orders_total.labels(status=status, region=region).inc()
                # Revenue in cents (average $50 order)
                order_value = random.gauss(5000, 2000)
                self.revenue.labels(currency="USD").inc(max(100, order_value))

    def tick(self) -> None:
        """
        Execute one simulation tick.
        Should be called periodically to keep metrics fresh.
        """
        if self.simulation_mode:
            self.simulate_request_batch(random.randint(5, 20))
            self.update_gauges()
            self.simulate_business_events(random.randint(0, 3))

    @property
    def request_count(self) -> int:
        """Return total number of requests recorded."""
        return self._request_count

    @property
    def metric_names(self) -> List[str]:
        """Return list of all registered metric names."""
        return [desc.name for desc in self.registry.collect()]
