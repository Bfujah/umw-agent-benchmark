"""
UMW Agentic Framework.

Public API:
    from umw_agentic import DeterministicOrchestrator, diagnose

    orch = DeterministicOrchestrator()
    diag = orch.diagnose_sync(cycle_path="path/to/cycle.csv")
    print(diag.narrative)

The convenience `diagnose()` function wraps the default orchestrator for
one-shot calls.
"""

from .classifiers import (
    SurfaceConditionClassifier, ToolConditionClassifier,
    SURFACE_CLASSES, TOOL_CLASSES,
)
from .core import Agent, AgentOutput, WeldingDiagnostic, make_stub_output
from .features import (
    extract_all_features, feature_names, load_signal, load_parameters,
    N_FEATURES,
)
from .investigation import (
    InvestigationError,
    fetch_per_class_probabilities,
    fetch_raw_signal_slice,
    get_calibration_metadata,
    get_top_features_for_prediction,
    summarize_per_sensor_contribution,
)
from .llm_orchestrator import (
    Conversation,
    DiagnosticReport,
    INVESTIGATION_TOOLS,
    LLMOrchestrator,
    SYSTEM_PROMPT,
)
from .llm_provider import (
    AnthropicProvider,
    LLMProvider,
    LLMResponse,
    MockLLMProvider,
    ToolCall,
    ToolDefinition,
    ToolResult,
)
from .orchestrator import DeterministicOrchestrator
from .reports import format_json_report, format_text_report
from .sensor_analyst import SensorAnalyst
from .stubs import DegradationTracker, MaintenancePlanner, QualityPredictor

__version__ = "0.1.0"


def diagnose(cycle_path: str, model_dir: str | None = None) -> WeldingDiagnostic:
    """
    Convenience: run a full diagnostic on one cycle synchronously.

    Equivalent to:
        DeterministicOrchestrator(model_dir=model_dir).diagnose_sync(cycle_path)
    """
    return DeterministicOrchestrator(model_dir=model_dir).diagnose_sync(cycle_path)


__all__ = [
    # Core types
    "Agent",
    "AgentOutput",
    "WeldingDiagnostic",
    "make_stub_output",
    # Engines (real)
    "SensorAnalyst",
    "ToolConditionClassifier",
    "SurfaceConditionClassifier",
    # Engines (stubs)
    "QualityPredictor",
    "DegradationTracker",
    "MaintenancePlanner",
    # Orchestrators
    "DeterministicOrchestrator",
    "LLMOrchestrator",
    "Conversation",
    "DiagnosticReport",
    "INVESTIGATION_TOOLS",
    "SYSTEM_PROMPT",
    # LLM providers
    "LLMProvider",
    "AnthropicProvider",
    "MockLLMProvider",
    "LLMResponse",
    "ToolCall",
    "ToolDefinition",
    "ToolResult",
    # Convenience
    "diagnose",
    "format_text_report",
    "format_json_report",
    # Feature extraction
    "extract_all_features",
    "feature_names",
    "load_signal",
    "load_parameters",
    # Constants
    "TOOL_CLASSES",
    "SURFACE_CLASSES",
    "N_FEATURES",
    # Investigation functions
    "InvestigationError",
    "fetch_per_class_probabilities",
    "fetch_raw_signal_slice",
    "get_calibration_metadata",
    "get_top_features_for_prediction",
    "summarize_per_sensor_contribution",
]
