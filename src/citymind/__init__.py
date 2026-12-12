"""CityMind runs local inference without native ONNX usage reporting."""
import os

# Chroma and NeMo can import ONNX Runtime before the E5 adapter is constructed.
os.environ["ORT_DISABLE_TELEMETRY"] = "1"
