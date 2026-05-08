"""
Test Suite for K8s Monitor Custom Exporter

Tests cover:
    - Metric registration and naming
    - Request recording accuracy
    - Simulation data generation
    - Gauge value updates
    - HTTP endpoint responses (via WSGI interface)

Run with: pytest tests/ -v
"""

import unittest
from typing import Dict, Any, List
import io

import sys
import os

# Add src to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.collectors import ApplicationMetricsCollector, MetricConfig
from src.exporter import MetricsExporterApp, ExporterConfig


class TestApplicationMetricsCollector(unittest.TestCase):
    """Test cases for the ApplicationMetricsCollector class."""

    def setUp(self) -> None:
        """Create a fresh collector for each test."""
        self.collector = ApplicationMetricsCollector(
            namespace="test_app",
            simulation_mode=False,
        )

    def test_metric_registration(self) -> None:
        """Verify all expected metrics are registered."""
        names = self.collector.metric_names

        expected_metrics = [
            "test_app_requests_total",
            "test_app_request_duration_seconds",
            "test_app_request_size_bytes",
            "test_app_response_size_bytes",
            "test_app_active_users",
            "test_app_signups_total",
            "test_app_orders_total",
            "test_app_revenue_total",
            "test_app_database_connection_pool_usage_ratio",
            "test_app_cache_hit_ratio",
            "test_app_queue_depth",
            "test_app_info",
            "test_app_health_status",
        ]

        for metric in expected_metrics:
            self.assertIn(metric, names, f"Metric '{metric}' not found in registry")

    def test_namespace_prefix(self) -> None:
        """Verify metric names are prefixed with namespace."""
        custom = ApplicationMetricsCollector(namespace="myapp", simulation_mode=False)
        for name in custom.metric_names:
            self.assertTrue(
                name.startswith("myapp_") or name.startswith("myapp_"),
                f"Metric '{name}' does not start with namespace prefix",
            )

    def test_record_request(self) -> None:
        """Verify request recording increments counters."""
        initial_count = self.collector.request_count

        self.collector.record_request(
            method="GET",
            status="200",
            endpoint="/api/test",
            duration_seconds=0.1,
            request_size_bytes=100,
            response_size_bytes=200,
        )

        self.assertEqual(self.collector.request_count, initial_count + 1)

    def test_record_request_with_labels(self) -> None:
        """Verify request recording with different label combinations."""
        test_cases = [
            ("GET", "200", "/api/users"),
            ("POST", "201", "/api/orders"),
            ("GET", "404", "/api/missing"),
            ("POST", "500", "/api/error"),
        ]

        for method, status, endpoint in test_cases:
            self.collector.record_request(
                method=method,
                status=status,
                endpoint=endpoint,
                duration_seconds=0.05,
            )

        self.assertEqual(self.collector.request_count, len(test_cases))

    def test_simulation_mode_flag(self) -> None:
        """Verify simulation mode can be disabled."""
        collector = ApplicationMetricsCollector(simulation_mode=False)
        self.assertFalse(collector.simulation_mode)

        collector = ApplicationMetricsCollector(simulation_mode=True)
        self.assertTrue(collector.simulation_mode)

    def test_simulate_request_batch(self) -> None:
        """Verify batch simulation generates requests."""
        collector = ApplicationMetricsCollector(simulation_mode=True)
        initial = collector.request_count

        collector.simulate_request_batch(count=50)

        self.assertEqual(collector.request_count, initial + 50)

    def test_update_gauges(self) -> None:
        """Verify gauge updates do not raise exceptions."""
        collector = ApplicationMetricsCollector(simulation_mode=True)
        # Should not raise
        collector.update_gauges()

    def test_tick(self) -> None:
        """Verify tick updates metrics in simulation mode."""
        collector = ApplicationMetricsCollector(simulation_mode=True)
        initial = collector.request_count

        collector.tick()

        self.assertGreater(collector.request_count, initial)

    def test_default_endpoints(self) -> None:
        """Verify default endpoint configurations exist."""
        self.assertGreater(len(self.collector.DEFAULT_ENDPOINTS), 0)

        for ep in self.collector.DEFAULT_ENDPOINTS:
            self.assertIsInstance(ep, MetricConfig)
            self.assertTrue(ep.path.startswith("/"))
            self.assertGreater(len(ep.methods), 0)

    def test_metric_config_dataclass(self) -> None:
        """Verify MetricConfig dataclass behavior."""
        config = MetricConfig(
            path="/test",
            methods=["GET"],
            error_rate=0.1,
            latency_base_ms=100.0,
        )
        self.assertEqual(config.path, "/test")
        self.assertEqual(config.methods, ["GET"])
        self.assertEqual(config.error_rate, 0.1)


class TestExporterApp(unittest.TestCase):
    """Test cases for the MetricsExporterApp WSGI application."""

    def setUp(self) -> None:
        """Create a test app instance."""
        self.config = ExporterConfig()
        self.config.SIMULATION_MODE = False
        self.app = MetricsExporterApp(self.config)

    def _make_request(self, path: str, method: str = "GET") -> Dict[str, Any]:
        """Helper to create a WSGI environ dict."""
        return {
            "REQUEST_METHOD": method,
            "PATH_INFO": path,
            "QUERY_STRING": "",
            "SERVER_NAME": "localhost",
            "SERVER_PORT": "8080",
            "HTTP_HOST": "localhost:8080",
            "wsgi.input": io.BytesIO(),
            "wsgi.errors": io.StringIO(),
            "wsgi.url_scheme": "http",
        }

    def _start_response(self, status: str, headers: List[tuple]) -> Any:
        """Capture WSGI start_response output."""
        self._last_status = status
        self._last_headers = headers
        return lambda x: None

    def test_metrics_endpoint(self) -> None:
        """Verify /metrics returns Prometheus-formatted data."""
        environ = self._make_request("/metrics")
        result = self.app(environ, self._start_response)
        body = b"".join(result)

        self.assertEqual(self._last_status, "200 OK")
        self.assertTrue(len(body) > 0)
        # Check for Prometheus content type
        header_dict = dict(self._last_headers)
        self.assertIn("Content-Type", header_dict)
        self.assertTrue(
            "text/plain" in header_dict["Content-Type"]
            or "application/openmetrics" in header_dict["Content-Type"]
        )

    def test_health_endpoint(self) -> None:
        """Verify /health returns 200 OK."""
        environ = self._make_request("/health")
        result = self.app(environ, self._start_response)
        body = b"".join(result)

        self.assertEqual(self._last_status, "200 OK")
        self.assertEqual(body, b"ok\n")

    def test_ready_endpoint(self) -> None:
        """Verify /ready returns 200 OK."""
        environ = self._make_request("/ready")
        result = self.app(environ, self._start_response)
        body = b"".join(result)

        self.assertEqual(self._last_status, "200 OK")
        self.assertEqual(body, b"ready\n")

    def test_root_endpoint(self) -> None:
        """Verify / returns info page."""
        environ = self._make_request("/")
        result = self.app(environ, self._start_response)
        body = b"".join(result)

        self.assertEqual(self._last_status, "200 OK")
        self.assertIn(b"K8s Monitor Custom Exporter", body)

    def test_404_endpoint(self) -> None:
        """Verify unknown paths return 404."""
        environ = self._make_request("/nonexistent")
        result = self.app(environ, self._start_response)
        body = b"".join(result)

        self.assertEqual(self._last_status, "404 Not Found")
        self.assertEqual(body, b"Not Found\n")


class TestExporterConfig(unittest.TestCase):
    """Test cases for ExporterConfig."""

    def test_default_config(self) -> None:
        """Verify default configuration values."""
        config = ExporterConfig()
        self.assertEqual(config.PORT, 8080)
        self.assertEqual(config.METRICS_PATH, "/metrics")
        self.assertEqual(config.LOG_LEVEL, "info")
        self.assertTrue(config.SIMULATION_MODE)

    def test_config_from_env(self) -> None:
        """Verify config can be loaded from environment."""
        import os
        os.environ["EXPORTER_PORT"] = "9090"
        os.environ["SIMULATION_MODE"] = "false"

        config = ExporterConfig.from_env()
        self.assertEqual(config.PORT, 9090)
        self.assertFalse(config.SIMULATION_MODE)

        # Clean up
        del os.environ["EXPORTER_PORT"]
        del os.environ["SIMULATION_MODE"]

    def test_config_to_dict(self) -> None:
        """Verify config serialization to dict."""
        config = ExporterConfig()
        d = config.to_dict()

        self.assertIsInstance(d, dict)
        self.assertIn("port", d)
        self.assertIn("metrics_path", d)
        self.assertIn("simulation_mode", d)


if __name__ == "__main__":
    unittest.main(verbosity=2)
