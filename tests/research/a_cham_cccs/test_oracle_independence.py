import ast
from pathlib import Path


def _imports(source: str) -> set[str]:
    tree = ast.parse(source)
    return {
        node.module or ""
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
    } | {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    }


def test_concrete_oracle_has_no_reference_construction_imports():
    root = Path(__file__).resolve().parents[3]
    source = (root / "src/fire_agent_demo/research/a_cham_cccs/oracle/exhaustive.py").read_text(encoding="utf-8")
    forbidden = (
        "certificate.features",
        "extract_certificate_features",
        "open_product.transitions",
        "context.compiler",
        "behavioural.gcsi",
        "behavioural.cart",
    )
    assert not [item for item in forbidden if item in source]
    projection = (
        root / "src/fire_agent_demo/research/a_cham_cccs/oracle/observation_projection.py"
    ).read_text(encoding="utf-8")
    assert not {
        item for item in _imports(projection) if "features" in item or "open_product" in item
    }


def test_algorithm_modules_do_not_read_gold_or_form_a_definition_cycle():
    root = Path(__file__).resolve().parents[3]
    gcsi = (root / "src/fire_agent_demo/research/a_cham_cccs/behavioural/abstraction.py").read_text(encoding="utf-8")
    generator = (root / "src/fire_agent_demo/research/a_cham_cccs/behavioural/context_generator.py").read_text(encoding="utf-8")
    cart = (root / "src/fire_agent_demo/research/a_cham_cccs/behavioural/cart.py").read_text(encoding="utf-8")
    assert not {item for item in _imports(gcsi) if "cart" in item or "testing" in item}
    assert not {item for item in _imports(generator) if "gcsi" in item or "cart" in item}
    assert not {item for item in _imports(cart) if "gold" in item or "evaluator" in item}
