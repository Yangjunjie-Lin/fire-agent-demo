from __future__ import annotations

from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
ZH_DOCS = REPO_ROOT / "docs" / "zh-CN"
ARCHIVE = ZH_DOCS / "archive"
OLD_PHASE_DOCS = ARCHIVE / "old_phase_docs"

CANONICAL_DOCS = [
    ZH_DOCS / "README.md",
    ZH_DOCS / "00-项目概览.md",
    ZH_DOCS / "01-系统架构.md",
    ZH_DOCS / "02-方法论与创新点.md",
    ZH_DOCS / "03-运行测试与下一步计划.md",
]

OLD_CANONICAL_NAMES = [
    "03-模块映射与能力地图.md",
    "04-Demo运行与测试指南.md",
    "05-安全边界与HITL.md",
    "06-阶段性总结-Prototype-Demo-v1.md",
    "07-下一阶段计划-Full-Capability-Invocation.md",
]


class TestDocsSlimming(unittest.TestCase):
    def test_slim_canonical_docs_exist(self):
        for path in CANONICAL_DOCS:
            with self.subTest(path=path):
                self.assertTrue(path.is_file())

    def test_old_phase_docs_archived(self):
        self.assertTrue(OLD_PHASE_DOCS.is_dir())
        for name in OLD_CANONICAL_NAMES:
            with self.subTest(name=name):
                self.assertFalse((ZH_DOCS / name).exists())
                self.assertTrue((OLD_PHASE_DOCS / name).is_file())

    def test_archive_root_is_lightweight(self):
        self.assertTrue((ARCHIVE / "README.md").is_file())
        archive_files = [path.name for path in ARCHIVE.glob("*.md")]
        self.assertEqual(archive_files, ["README.md"])

    def test_readmes_link_only_slim_chinese_mainline(self):
        readmes = [
            REPO_ROOT / "README.md",
            REPO_ROOT / "README.zh-CN.md",
            REPO_ROOT / "docs" / "README.md",
            ZH_DOCS / "README.md",
        ]
        expected = [
            "00-项目概览.md",
            "01-系统架构.md",
            "02-方法论与创新点.md",
            "03-运行测试与下一步计划.md",
        ]
        forbidden = [
            "03-模块映射与能力地图.md",
            "04-Demo运行与测试指南.md",
            "05-安全边界与HITL.md",
            "06-阶段性总结-Prototype-Demo-v1.md",
            "07-下一阶段计划-Full-Capability-Invocation.md",
        ]
        for path in readmes:
            text = path.read_text(encoding="utf-8")
            with self.subTest(path=path):
                for item in expected:
                    self.assertIn(item, text)
                for item in forbidden:
                    self.assertNotIn(item, text)

    def test_consolidated_03_contains_required_sections_and_corrections(self):
        text = (ZH_DOCS / "03-运行测试与下一步计划.md").read_text(encoding="utf-8")
        for section in (
            "## 1. 当前能力状态",
            "## 2. 模块映射",
            "## 3. 推荐 Demo Route",
            "## 4. 三层脚本结构",
            "## 5. 测试命令",
            "## 6. 安全边界",
            "## 7. 当前限制",
            "## 8. 下一阶段计划",
        ):
            with self.subTest(section=section):
                self.assertIn(section, text)
        self.assertIn("| Data Browser | connected | read_only |", text)
        self.assertIn("| Versioned Evaluation Summary | reporting component | preview |", text)
        self.assertIn("verified as non-executable", text)


if __name__ == "__main__":
    unittest.main()
