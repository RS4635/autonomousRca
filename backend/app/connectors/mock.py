"""Explicit fixture connector for local demonstrations and tests."""

from app.schemas.investigation import EvidenceArtifact, EvidenceQuery


class MockReadOnlyConnector:
    read_only = True
    is_mock = True

    def __init__(self, operation, artifacts: list[EvidenceArtifact]) -> None:
        self.operation = operation
        self.artifacts = artifacts

    def execute(self, request: EvidenceQuery) -> list[EvidenceArtifact]:
        return [item for item in self.artifacts if item.service == request.service
                and request.start <= item.observed_at <= request.end][:request.limit]
