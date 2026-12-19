import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from pydantic import ValidationError

from backend.config import HAND_MODEL, Settings


class ConfigTests(unittest.TestCase):
    def test_local_settings_and_environment_precedence(self):
        with TemporaryDirectory() as folder, patch.dict("os.environ", {}, clear=True):
            path = Path(folder) / ".env"
            self.assertEqual(Settings.load(path), Settings())
            path.write_text("MEO_PORT=8100\nMEO_MODEL=local\n", encoding="utf-8")
            self.assertEqual(Settings.load(path).port, 8100)
            with patch.dict("os.environ", MEO_PORT="8200"):
                self.assertEqual(Settings.load(path), Settings(port=8200, model="local"))
            path.write_text("MEO_PORT=65536", encoding="utf-8")
            with self.assertRaises(ValidationError):
                Settings.load(path)

    def test_hand_model_is_bundled(self):
        self.assertTrue(HAND_MODEL.is_absolute() and HAND_MODEL.is_file())
