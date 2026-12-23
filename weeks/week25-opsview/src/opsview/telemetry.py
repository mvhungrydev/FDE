"""Set up OpenTelemetry once per process: traces and metrics, with a resource that says
which service, version and environment produced them.

In production the exporters send OTLP to a collector (the ADOT collector on ECS, or a
vendor's endpoint). In tests they keep everything in memory so assertions can read it.
"""

from __future__ import annotations

from dataclasses import dataclass

from opentelemetry import metrics, trace
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader, MetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExporter
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter


@dataclass
class Telemetry:
    tracer_provider: TracerProvider
    meter_provider: MeterProvider
    spans: InMemorySpanExporter | None = None
    metric_reader: MetricReader | None = None

    def tracer(self, name: str = "p3") -> trace.Tracer:
        return self.tracer_provider.get_tracer(name)

    def meter(self, name: str = "p3") -> metrics.Meter:
        return self.meter_provider.get_meter(name)


def setup(
    service: str,
    version: str,
    environment: str,
    *,
    span_exporter: SpanExporter | None = None,
    metric_reader: MetricReader | None = None,
    make_global: bool = False,
) -> Telemetry:
    """Providers for one service. With no exporter/reader given, keep data in memory."""
    resource = Resource.create(
        {
            "service.name": service,
            "service.version": version,
            "deployment.environment.name": environment,
        }
    )
    memory = None
    if span_exporter is None:
        span_exporter = memory = InMemorySpanExporter()
    tracer_provider = TracerProvider(resource=resource)
    # SimpleSpanProcessor exports synchronously, which tests need. Production uses
    # BatchSpanProcessor so a slow collector never slows a request down.
    tracer_provider.add_span_processor(SimpleSpanProcessor(span_exporter))
    reader = metric_reader or InMemoryMetricReader()
    meter_provider = MeterProvider(resource=resource, metric_readers=[reader])
    if make_global:
        trace.set_tracer_provider(tracer_provider)
        metrics.set_meter_provider(meter_provider)
    return Telemetry(tracer_provider, meter_provider, memory, reader)
