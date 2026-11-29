import pytest


@pytest.fixture(autouse=True)
def _deterministic_ai(stub_ai):
    """API/integration tests never call OpenRouter nor load the HF model."""
    return stub_ai
