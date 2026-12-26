from __future__ import annotations
import logging
import sys
from pathlib import Path

try:
    from fastmcp import FastMCP
except ImportError as exc:  
    raise RuntimeError("Install mcp_server/requirements.txt before starting the MCP server") from exc

try:
    from .config import get_settings
    from .tools.cart import register_cart_tools
    from .tools.orders import register_order_tools
    from .tools.restaurants import register_restaurant_tools
except ImportError: 
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from app.config import get_settings
    from app.tools.cart import register_cart_tools
    from app.tools.orders import register_order_tools
    from app.tools.restaurants import register_restaurant_tools

logger = logging.getLogger("twiggy.mcp")
mcp=FastMCP("Twiggy Genie MCP")
register_restaurant_tools(mcp)
register_cart_tools(mcp)
register_order_tools(mcp)


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    settings = get_settings()
    logger.info(
        "Starting Twiggy Genie MCP server on %s:%s/mcp (backend=%s)",
        settings.mcp_host,
        settings.mcp_port,
        settings.backend_url,
    )
    mcp.run(
        transport="streamable-http",
        host=settings.mcp_host,
        port=settings.mcp_port,
        path="/mcp",
    )


if __name__ == "__main__":
    main()
