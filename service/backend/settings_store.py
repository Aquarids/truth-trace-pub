import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
from time import monotonic

from service.backend.config import RequestSettings, Settings


MODEL_TEST_SECONDS = 300


class SettingsStore:
    def __init__(self, defaults: Settings):
        self.path = Path(defaults.settings_file)
        self.lock = Lock()
        self.current = defaults
        self._model_test = None
        if self.path.exists():
            stored = RequestSettings.model_validate_json(self.path.read_text(encoding="utf-8"))
            self.current = defaults.resolve(stored)

    @staticmethod
    def _model_connection(settings: Settings):
        return settings.llm_model_id, settings.llm_base_url, settings.llm_api_key

    def test_model(self, overrides: RequestSettings, probe):
        with self.lock:
            candidate = self.current.resolve(overrides)
            self._model_test = None
        probe(candidate)
        with self.lock:
            self._model_test = self._model_connection(candidate), monotonic() + MODEL_TEST_SECONDS

    def save(self, overrides: RequestSettings):
        with self.lock:
            updated = self.current.resolve(overrides)
            current_model = self._model_connection(self.current)
            next_model = self._model_connection(updated)
            model_changed = next_model != current_model
            key_removed = next_model[:2] == current_model[:2] and next_model[2] == ""
            if model_changed and not key_removed:
                tested = self._model_test
                if tested is None or tested[0] != next_model or tested[1] <= monotonic():
                    raise ValueError("Test this verification model connection successfully before saving.")
            fields = {key: getattr(updated, key) for key in RequestSettings.model_fields}
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.path.parent, delete=False) as handle:
                temp_path = Path(handle.name)
                try:
                    json.dump(fields, handle, ensure_ascii=False, indent=2)
                    handle.flush()
                    temp_path.replace(self.path)
                finally:
                    temp_path.unlink(missing_ok=True)
            self.current = updated
            if model_changed:
                self._model_test = None
            return updated
