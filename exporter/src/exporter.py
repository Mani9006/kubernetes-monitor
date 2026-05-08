"""
K8s Monitor Custom Metrics Exporter - Main Application

A production-ready Prometheus metrics exporter built with Python.
Exposes application-level metrics via an HTTP endpoint for scraping
by Prometheus.

Features:
    - Prometheus /metrics endpoint on configurable port
    - Health check endpoints (/health, /ready)
    - Simulated metrics generation for demonstration
    - Graceful shutdown handling
    - Structured logging
    - Type-annotated throughout

Usage:
    # Run the exporter directly
    python -m src.exporter

    # Or import and create app
    from src.exporter import create_app
    app = create_app()
"""

import os
import sys
import time
import signal
import logging
import threading
from typing import Optional, Dict, Any
from wsgiref.simple_server import make_server, WSGIServer
from socketserver import ThreadingMixIn

from prometheus_client import (
    make_wsgi_app,
    generate_latest,
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
)
from collectors import ApplicationMetricsCollector

# ---------------------------------------------------------------------------
# Logging Configuration
# ---------------------------------------------------------------------------
LOG_FORMAT = "%(asctime)s [%(levelname)s] %(name)s - %(message)s"
logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
logger = logging.getLogger("exporter")

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------


class ExporterConfig:
    """
    Configuration for the metrics exporter.

    All values can be overridden via environment variables.
    """

    PORT: int = int(os.environ.get("EXPORTER_PORT", "8080"))
    METRICS_PATH: str = os.environ.get("METRICS_PATH", "/metrics")
    LOG_LEVEL: str = os.environ.get("LOG_LEVEL", "info")
    SIMULATION_MODE: bool = os.environ.get("SIMULATION_MODE", "true").lower() in (
        "true", "1", "yes", "on"
    )
    SIMULATION_INTERVAL: float = float(
        os.environ.get("SIMULATION_INTERVAL", "5.0")
    )
    NAMESPACE: str = os.environ.get("METRIC_NAMESPACE", "app")

    @classmethod
    def from_env(cls) -> "ExporterConfig":
        """Create config from environment variables."""
        return cls()

    def to_dict(self) -> Dict[str, Any]:
        """Return configuration as a dictionary."""
        return {
            "port": self.PORT,
            "metrics_path": self.METRICS_PATH,
            "log_level": self.LOG_LEVEL,
            "simulation_mode": self.SIMULATION_MODE,
            "simulation_interval": self.SIMULATION_INTERVAL,
            "namespace": self.NAMESPACE,
        }


# ---------------------------------------------------------------------------
# Threading HTTP Server
# ---------------------------------------------------------------------------


class ThreadedWSGIServer(ThreadingMixIn, WSGIServer):
    """WSGI server that handles requests in separate threads."""
    daemon_threads = True
    allow_reuse_address = True


# ---------------------------------------------------------------------------
# WSGI Application
# ---------------------------------------------------------------------------


class MetricsExporterApp:
    """
    WSGI application for the custom metrics exporter.

    Handles routing for:
        - /metrics    : Prometheus scrape endpoint
        - /health     : Liveness probe endpoint
        - /ready      : Readiness probe endpoint
        - /           : Root info endpoint
    """

    def __init__(self, config: ExporterConfig) -> None:
        """
        Initialize the exporter application.

        Args:
            config: Exporter configuration instance
        """
        self.config = config
        self.registry = CollectorRegistry()
        self.collector = ApplicationMetricsCollector(
            namespace=config.NAMESPACE,
            registry=self.registry,
            simulation_mode=config.SIMULATION_MODE,
        )
        self._shutdown_event = threading.Event()
        self._simulation_thread: Optional[threading.Thread] = None

        # Set log level
        logging.getLogger().setLevel(getattr(logging, config.LOG_LEVEL.upper(), logging.INFO))

        logger.info("MetricsExporterApp initialized: %s", config.to_dict())

    def start_simulation(self) -> None:
        """Start the background simulation thread."""
        if not self.config.SIMULATION_MODE:
            logger.info("Simulation mode disabled, skipping background thread")
            return

        self._simulation_thread = threading.Thread(
            target=self._simulation_loop,
            name="simulation",
            daemon=True,
        )
        self._simulation_thread.start()
        logger.info(
            "Simulation thread started (interval=%.1fs)",
            self.config.SIMULATION_INTERVAL,
        )

    def _simulation_loop(self) -> None:
        """Background loop that periodically updates simulated metrics."""
        while not self._shutdown_event.is_set():
            try:
                self.collector.tick()
            except Exception as exc:
                logger.error("Simulation tick failed: %s", exc)
            self._shutdown_event.wait(timeout=self.config.SIMULATION_INTERVAL)

    def shutdown(self) -> None:
        """Signal the simulation thread to stop."""
        logger.info("Shutting down exporter...")
        self._shutdown_event.set()
        if self._simulation_thread and self._simulation_thread.is_alive():
            self._simulation_thread.join(timeout=5.0)

    def _response(
        self,
        status: str,
        body: bytes,
        content_type: str = "text/plain",
    ) -> tuple:
        """Build a WSGI response tuple."""
        headers = [
            ("Content-Type", content_type),
            ("Content-Length", str(len(body))),
        ]
        return status, headers, body

    def __call__(self, environ: Dict[str, Any], start_response: Any) -> Any:
        """
        WSGI application entry point.

        Args:
            environ: WSGI environment dictionary
            start_response: WSGI start response callable

        Returns:
            Iterable response body
        """
        method = environ.get("REQUEST_METHOD", "GET")
        path = environ.get("PATH_INFO", "/")

        # Route handling
        if path == self.config.METRICS_PATH and method == "GET":
            return self._handle_metrics(environ, start_response)
        elif path == "/health" and method == "GET":
            return self._handle_health(environ, start_response)
        elif path == "/ready" and method == "GET":
            return self._handle_ready(environ, start_response)
        elif path == "/" and method == "GET":
            return self._handle_root(environ, start_response)
        else:
            return self._handle_404(environ, start_response)

    def _handle_metrics(
        self, environ: Dict[str, Any], start_response: Any
    ) -> Any:
        """Handle /metrics - return Prometheus-formatted metrics."""
        try:
            body = generate_latest(self.registry)
            status = "200 OK"
            content_type = CONTENT_TYPE_LATEST
        except Exception as exc:
            logger.error("Failed to generate metrics: %s", exc)
            body = f"# Error generating metrics: {exc}\n".encode("utf-8")
            status = "500 Internal Server Error"
            content_type = "text/plain; charset=utf-8"

        status_line, headers, _ = self._response(status, body, content_type)
        start_response(status_line, headers)
        return [body]

    def _handle_health(
        self, environ: Dict[str, Any], start_response: Any
    ) -> Any:
        """Handle /health - liveness probe."""
        body = b"ok\n"
        status, headers, _ = self._response("200 OK", body)
        start_response(status, headers)
        return [body]

    def _handle_ready(
        self, environ: Dict[str, Any], start_response: Any
    ) -> Any:
        """Handle /ready - readiness probe."""
        body = b"ready\n"
        status, headers, _ = self._response("200 OK", body)
        start_response(status, headers)
        return [body]

    def _handle_root(
        self, environ: Dict[str, Any], start_response: Any
    ) -> Any:
        """Handle / - root endpoint with info."""
        info = (
            f"K8s Monitor Custom Exporter v1.0.0\n"
            f"Namespace: {self.config.NAMESPACE}\n"
            f"Simulation: {self.config.SIMULATION_MODE}\n"
            f"Metrics: {self.config.METRICS_PATH}\n"
            f"Health: /health\n"
            f"Ready: /ready\n"
        )
        body = info.encode("utf-8")
        status, headers, _ = self._response("200 OK", body)
        start_response(status, headers)
        return [body]

    def _handle_404(
        self, environ: Dict[str, Any], start_response: Any
    ) -> Any:
        """Handle unknown paths."""
        body = b"Not Found\n"
        status, headers, _ = self._response("404 Not Found", body)
        start_response(status, headers)
        return [body]


# ---------------------------------------------------------------------------
# Factory and Main
# ---------------------------------------------------------------------------


def create_app(config: Optional[ExporterConfig] = None) -> MetricsExporterApp:
    """
    Factory function to create a configured MetricsExporterApp.

    Args:
        config: Optional configuration; uses env defaults if not provided

    Returns:
        Configured MetricsExporterApp instance
    """
    config = config or ExporterConfig.from_env()
    return MetricsExporterApp(config)


def main() -> None:
    """
    Main entry point - parse config, create app, start server.
    Handles graceful shutdown on SIGINT/SIGTERM.
    """
    config = ExporterConfig.from_env()
    app = create_app(config)
    app.start_simulation()

    # Register signal handlers for graceful shutdown
    def _signal_handler(signum: int, frame: Any) -> None:
        logger.info("Received signal %d, initiating shutdown...", signum)
        app.shutdown()
        sys.exit(0)

    signal.signal(signal.SIGINT, _signal_handler)
    signal.signal(signal.SIGTERM, _signal_handler)

    # Start WSGI server
    logger.info("Starting server on port %d", config.PORT)
    server = make_server(
        "0.0.0.0", config.PORT, app, server_class=ThreadedWSGIServer
    )

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        logger.info("Keyboard interrupt received")
    finally:
        app.shutdown()
        server.shutdown()
        logger.info("Server stopped")


if __name__ == "__main__":
    main()
