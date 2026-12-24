import asyncio
import json
import httpx2
import requests
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client


EXPECTED_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


def _extract_payload(call_result) -> dict:
    sc = getattr(call_result, "structured_content", None) or getattr(call_result, "structuredContent", None)
    if sc is not None:
        return sc
    return json.loads(call_result.content[0].text)


def _is_err(call_result) -> bool:
    return bool(getattr(call_result, "is_error", False) or getattr(call_result, "isError", False))


async def _run_official_mcp_flow(server_url: str, token: str) -> None:
    mcp_url = f"{server_url}/mcp"
    async with httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"}) as http_client:
        async with streamable_http_client(mcp_url, http_client=http_client) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                init_result = await session.initialize()
                assert init_result.server_info.name == "twiggy-genie-mcp"

                tools_resp = await session.list_tools()
                names = {t.name for t in tools_resp.tools}
                assert names == EXPECTED_TOOLS
                for tool in tools_resp.tools:
                    schema = getattr(tool, "input_schema", None) or getattr(tool, "inputSchema", None)
                    assert schema is not None
                    assert tool.description

                # 1. search_restaurants
                sr = await session.call_tool("search_restaurants", {"city": "Bengaluru"})
                assert not _is_err(sr)
                sr_data = _extract_payload(sr)
                assert sr_data["count"] > 0

                # 2. get_menu
                gm = await session.call_tool("get_menu", {"restaurant_id": "R001"})
                assert not _is_err(gm)
                gm_data = _extract_payload(gm)
                assert gm_data["restaurant"]["id"] == "R001"

                # 3. add_to_cart
                ac = await session.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1})
                assert not _is_err(ac)
                ac_data = _extract_payload(ac)
                assert ac_data["item_count"] == 1

                # 4. view_cart
                vc = await session.call_tool("view_cart", {})
                assert not _is_err(vc)
                vc_data = _extract_payload(vc)
                assert vc_data["items"][0]["dish_id"] == "D0001"

                # 5. preview_order
                po = await session.call_tool("preview_order", {})
                assert not _is_err(po)
                po_data = _extract_payload(po)
                conf_id = po_data["confirmation_id"]
                assert conf_id

                # 6. place_order
                pl = await session.call_tool("place_order", {"confirmation_id": conf_id})
                assert not _is_err(pl)
                pl_data = _extract_payload(pl)
                order_id = pl_data["order_id"]
                assert pl_data["status"] == "PLACED"

                # 7. track_order
                tr = await session.call_tool("track_order", {"order_id": order_id})
                assert not _is_err(tr)
                tr_data = _extract_payload(tr)
                assert tr_data["order_id"] == order_id

                # 8. cancel_order
                ca = await session.call_tool("cancel_order", {"order_id": order_id, "reason": "Official SDK test"})
                assert not _is_err(ca)
                ca_data = _extract_payload(ca)
                assert ca_data["status"] == "CANCELLED"


def test_official_mcp_python_sdk_streamable_http(server_url):
    token = requests.post(
        f"{server_url}/api/eval/token",
        json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 800},
        timeout=5,
    ).json()["token"]
    asyncio.run(_run_official_mcp_flow(server_url, token))
