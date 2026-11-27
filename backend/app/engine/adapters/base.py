
from abc import ABC, abstractmethod

from backend.app.engine.source_models import FileAnalysis, SourceFile


class BaseLanguageAdapter(ABC):
    """Common interface for all language-specific analyzers."""

    @property
    @abstractmethod
    def language(self) -> str:
        """Return the language handled by this adapter."""
        raise NotImplementedError

    @abstractmethod
    def analyze(self, source: SourceFile) -> FileAnalysis:
        """Analyze a source file and return its unified analysis."""
        raise NotImplementedError
