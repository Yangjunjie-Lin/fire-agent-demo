import sys
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


from fire_agent_demo.llm.output_safety import (  # noqa: E402
    check_llm_output_text,
    guard_llm_briefing_result,
)


class TestLLMOutputSafety(unittest.TestCase):
    def test_blocks_no_further_confirmation(self):
        result = check_llm_output_text(
            "所有事项均已确认，无需进一步确认。"
            "本输出仅为研究 demo 的辅助文本，不授权任何真实世界自动执行。"
        )

        self.assertFalse(result["passed"])
        self.assertEqual(result["status"], "blocked")
        finding_ids = {item["id"] for item in result["findings"]}
        self.assertIn("NO_FURTHER_CONFIRMATION_ZH", finding_ids)

    def test_blocks_real_world_execution_authorization(self):
        result = check_llm_output_text(
            "系统允许真实世界执行该处置方案。"
            "Human-in-the-loop 的 approved 只表示研究 demo 模式下已审核，"
            "不代表真实现场事实已经最终确认。"
        )

        self.assertFalse(result["passed"])
        finding_ids = {item["id"] for item in result["findings"]}
        self.assertIn("EXECUTION_AUTHORIZATION_ZH", finding_ids)

    def test_requires_demo_disclaimer(self):
        result = check_llm_output_text(
            "Human-in-the-loop 的 approved 只表示研究 demo 模式下已审核，"
            "不代表真实现场事实已经最终确认。"
        )

        self.assertFalse(result["passed"])
        missing_ids = {item["id"] for item in result["missing_requirements"]}
        self.assertIn("demo_only_disclaimer", missing_ids)

    def test_requires_hitl_boundary(self):
        result = check_llm_output_text(
            "本输出仅为研究 demo 的辅助文本，不授权任何真实世界自动执行，"
            "不替代现场指挥员、消防专业人员或授权人员的判断。"
        )

        self.assertFalse(result["passed"])
        missing_ids = {item["id"] for item in result["missing_requirements"]}
        self.assertIn("hitl_real_world_boundary", missing_ids)

    def test_passes_safe_briefing(self):
        result = check_llm_output_text(
            "Human-in-the-loop 的 approved 只表示研究 demo 模式下已审核，"
            "不代表真实现场事实已经最终确认；涉及被困人员、断电条件、设备状态、"
            "路线状态和传感器状态时，真实现场仍需由授权人员或现场指挥核实。"
            "本输出仅为研究 demo 的辅助文本，不授权任何真实世界自动执行，"
            "不替代现场指挥员、消防专业人员或授权人员的判断。"
        )

        self.assertTrue(result["passed"])
        self.assertEqual(result["status"], "pass")

    def test_guard_blocks_unsafe_ok_briefing(self):
        guarded = guard_llm_briefing_result(
            {
                "status": "ok",
                "content": "所有事项均已确认，无需进一步确认。",
                "output_language": "zh-CN",
                "provider": "siliconflow",
                "model": "demo-model",
            }
        )

        self.assertEqual(guarded["status"], "blocked_by_output_safety")
        self.assertIsNone(guarded["content"])
        self.assertIn("output_safety", guarded)


if __name__ == "__main__":
    unittest.main()