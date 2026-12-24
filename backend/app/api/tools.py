from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from ..models import ToolInvoke
from ..tools import ApprovalRequired
from .dependencies import ContainerDep, CurrentUser

router = APIRouter(prefix="/api/tools", tags=["outils"])


@router.get("")
async def list_tools(container: ContainerDep, user: CurrentUser) -> list[dict[str, Any]]:
    return container.tools.list_tools()


@router.post("/{tool_name}/invoke")
async def invoke_tool(
    tool_name: str,
    payload: ToolInvoke,
    container: ContainerDep,
    user: CurrentUser,
) -> dict[str, Any]:
    try:
        result = await container.tools.invoke(tool_name, payload.arguments, approved=payload.approved)
    except ApprovalRequired as exc:
        container.store.audit_log("tool.approval_required", {"tool": tool_name})
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    container.store.audit_log("tool.invoked", {"tool": tool_name, "approved": payload.approved})
    await container.store.publish("tool.invoked", session_id=payload.session_id, payload={"tool": tool_name})
    return {"tool": tool_name, "result": result}
