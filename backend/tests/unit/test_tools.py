import asyncio

import pytest

from app.tools import ApprovalRequired, ToolDefinition, ToolRegistry


def make_registry() -> ToolRegistry:
    registry = ToolRegistry()
    registry.register(
        ToolDefinition(
            name="read.demo",
            description="Lecture de démonstration",
            permission="read",
            requires_approval=False,
            input_schema={"type": "object"},
            handler=lambda args: {"value": args["value"]},
        )
    )
    registry.register(
        ToolDefinition(
            name="write.demo",
            description="Écriture de démonstration",
            permission="write",
            requires_approval=True,
            input_schema={"type": "object"},
            handler=lambda args: {"ok": True},
        )
    )
    return registry


def test_read_tool_can_be_invoked_without_approval() -> None:
    assert asyncio.run(make_registry().invoke("read.demo", {"value": 42})) == {"value": 42}


def test_write_tool_requires_explicit_approval() -> None:
    registry = make_registry()
    with pytest.raises(ApprovalRequired):
        asyncio.run(registry.invoke("write.demo", {}))
    assert asyncio.run(registry.invoke("write.demo", {}, approved=True)) == {"ok": True}


def test_unknown_tool_and_public_metadata() -> None:
    registry = make_registry()
    with pytest.raises(KeyError, match="Outil inconnu"):
        asyncio.run(registry.invoke("missing", {}))
    public = {tool["name"]: tool for tool in registry.list_tools()}
    assert public["write.demo"]["permission"] == "write"
    assert "handler" not in public["write.demo"]
