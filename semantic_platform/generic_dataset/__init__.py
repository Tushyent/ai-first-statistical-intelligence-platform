"""Domain-neutral tabular dataset ingestion and semantic modelling."""

from .pipeline import DatasetPipeline, DatasetValidationError

__all__ = ["DatasetPipeline", "DatasetValidationError"]
