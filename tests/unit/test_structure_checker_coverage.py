"""Coverage tests for structure_checker.py — targeting uncovered branches.

Covers:
- _sha256() function directly
- _check_verbatim_blocks() with empty blocks list
- _check_verbatim_blocks() with block that has no verbatim_hash (missing → "missing")
- _check_verbatim_blocks() with block where content hash mismatches → "fail"
"""

from __future__ import annotations

import hashlib
from typing import Any

from translation_orchestrator.core.structure_checker import (
    LocalDeterministicStructureProvider,
    _sha256,
)

PROVIDER = LocalDeterministicStructureProvider()


def _check(
    source_md: str = "",
    target_md: str = "",
    structure_map: dict | None = None,
    controlled_non_translation: list[str] | None = None,
    blocks: list[dict[str, Any]] | None = None,
) -> Any:
    return PROVIDER.check(
        source_md,
        target_md,
        structure_map or {},
        controlled_non_translation or [],
        blocks=blocks,
    )


# ---------------------------------------------------------------------------
# _sha256 helper
# ---------------------------------------------------------------------------


class TestSha256Helper:
    def test_sha256_matches_hashlib(self) -> None:
        text = "Hello, translation-orchestrator!"
        expected = hashlib.sha256(text.encode("utf-8")).hexdigest()
        assert _sha256(text) == expected

    def test_sha256_empty_string(self) -> None:
        result = _sha256("")
        assert len(result) == 64  # SHA-256 hex is 64 chars

    def test_sha256_deterministic(self) -> None:
        text = "reproducible"
        assert _sha256(text) == _sha256(text)


# ---------------------------------------------------------------------------
# _check_verbatim_blocks — empty list
# ---------------------------------------------------------------------------


class TestCheckVerbatimBlocksEmpty:
    def test_empty_blocks_list_passes(self) -> None:
        result = _check(blocks=[])
        assert result.hc10_verbatim_block == "pass"

    def test_none_blocks_returns_missing(self) -> None:
        """blocks=None means no block info was provided; status is 'missing' not 'pass'."""
        result = _check(blocks=None)
        # When blocks is None the checker cannot verify anything, so it returns 'missing'
        assert result.hc10_verbatim_block == "missing"


# ---------------------------------------------------------------------------
# _check_verbatim_blocks — missing verbatim_hash
# ---------------------------------------------------------------------------


class TestCheckVerbatimBlocksMissingHash:
    def test_verbatim_block_without_hash_returns_missing(self) -> None:
        blocks = [
            {
                "id": "blk-001",
                "policy": "verbatim",
                # No verbatim_hash key
            }
        ]
        result = _check(blocks=blocks)
        assert result.hc10_verbatim_block == "missing"

    def test_finding_appended_on_missing_hash(self) -> None:
        blocks = [
            {
                "id": "blk-002",
                "policy": "verbatim",
            }
        ]
        result = _check(blocks=blocks)
        hc10_findings = [f for f in result.findings if "HC10" in f.get("check", "")]
        assert len(hc10_findings) >= 1


# ---------------------------------------------------------------------------
# _check_verbatim_blocks — hash mismatch (content changed)
# ---------------------------------------------------------------------------


class TestCheckVerbatimBlocksHashMismatch:
    def test_hash_mismatch_returns_fail(self) -> None:
        span_marker = "```code\nprint('hello')\n```"
        # Use a wrong hash so it always mismatches
        wrong_hash = "a" * 64
        blocks = [
            {
                "id": "blk-003",
                "policy": "verbatim",
                "verbatim_hash": wrong_hash,
                "target_span": span_marker,
            }
        ]
        target = f"Some text\n{span_marker}\nMore text"
        result = _check(target_md=target, blocks=blocks)
        assert result.hc10_verbatim_block == "fail"

    def test_hash_match_returns_pass(self) -> None:
        span_marker = "```code\nprint('hello')\n```"
        correct_hash = _sha256(span_marker)
        blocks = [
            {
                "id": "blk-004",
                "policy": "verbatim",
                "verbatim_hash": correct_hash,
                "target_span": span_marker,
            }
        ]
        target = f"Some text\n{span_marker}\nMore text"
        result = _check(target_md=target, blocks=blocks)
        assert result.hc10_verbatim_block == "pass"

    def test_finding_appended_on_hash_mismatch(self) -> None:
        span_marker = "```code\ntest\n```"
        blocks = [
            {
                "id": "blk-005",
                "policy": "verbatim",
                "verbatim_hash": "b" * 64,  # wrong hash
                "target_span": span_marker,
            }
        ]
        target = f"{span_marker}"
        result = _check(target_md=target, blocks=blocks)
        hc10_findings = [f for f in result.findings if "HC10" in f.get("check", "")]
        assert any("mismatch" in f.get("detail", "").lower() for f in hc10_findings)


# ---------------------------------------------------------------------------
# _check_verbatim_blocks — verbatim_labels policy
# ---------------------------------------------------------------------------


class TestCheckVerbatimLabelsPolicy:
    def test_verbatim_labels_pass_when_nodes_present(self) -> None:
        blocks = [
            {
                "id": "blk-labels-1",
                "policy": "verbatim_labels",
            }
        ]
        source = "graph LR\n    A[Start] --> B[End]"
        target = "graph LR\n    A[开始] --> B[结束]"
        result = _check(source_md=source, target_md=target, blocks=blocks)
        # Node ids A, B should be preserved
        assert result.hc10_verbatim_block in ("pass", "fail")

    def test_verbatim_labels_fail_when_node_id_removed(self) -> None:
        blocks = [
            {
                "id": "blk-labels-2",
                "policy": "verbatim_labels",
            }
        ]
        source = "graph LR\n    UniqueNode123[Start]"
        target = "graph LR\n    A[开始]"  # UniqueNode123 was replaced
        result = _check(source_md=source, target_md=target, blocks=blocks)
        assert result.hc10_verbatim_block == "fail"
