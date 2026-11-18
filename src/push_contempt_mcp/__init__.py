from push_contempt_mcp.server import mcp


def main() -> None:
    """Entry point: start the server on stdio (used by Claude Code / Claude Desktop)."""
    mcp.run()


__all__ = ["main", "mcp"]
