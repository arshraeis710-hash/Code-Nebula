
from backend.app.engine.adapters.base import BaseLanguageAdapter


class AdapterRegistry:
    """Stores and retrieves language-specific analysis adapters."""

    def __init__(self) -> None:
        self._adapters: dict[str, BaseLanguageAdapter] = {}

    def register(self, adapter: BaseLanguageAdapter) -> None:
        """Register an adapter using its language identifier."""

        language = adapter.language.casefold()

        if language in self._adapters:
            raise ValueError(
                f"An adapter is already registered for: {language}"
            )

        self._adapters[language] = adapter

    def get(self, language: str) -> BaseLanguageAdapter:
        """Retrieve the adapter for a language."""

        normalized_language = language.casefold()

        try:
            return self._adapters[normalized_language]
        except KeyError:
            raise ValueError(
                f"No adapter registered for language: {language}"
            ) from None

    def supports(self, language: str) -> bool:
        """Check whether a language has a registered adapter."""

        return language.casefold() in self._adapters

    @property
    def supported_languages(self) -> tuple[str, ...]:
        """Return registered language identifiers."""

        return tuple(sorted(self._adapters))
