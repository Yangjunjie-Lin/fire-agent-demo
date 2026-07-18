from __future__ import annotations

import sys
import unittest
from pathlib import Path

from fire_agent_demo.shared.paths import REPO_ROOT

SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fire_agent_demo.shared.resources.loader import load_resource_bundle  # noqa: E402


FORMAL_CONFIG = REPO_ROOT / "configs" / "resources" / "formal_reviewed_v1.yaml"


class TestFormalBundleFails(unittest.TestCase):
    def test_formal_reviewed_bundle_fails_on_current_candidate_assets(self):
        self.assertTrue(FORMAL_CONFIG.is_file())
        with self.assertRaises(ValueError) as ctx:
            load_resource_bundle(FORMAL_CONFIG, repo_root=REPO_ROOT)
        message = str(ctx.exception)
        self.assertIn("unreviewed", message.lower())
        self.assertIn("allow_unreviewed_assets=false", message)


if __name__ == "__main__":
    unittest.main()
