# eBay MCP 4.2.0

This [upstream release](https://github.com/YosefHayim/ebay-mcp/tree/v4.2.0) uses stdio only. Replace the former port 3000 URL with a client command that launches one process per session. Keep stdin open with -i and leave TTY allocation off. HTTP health checks and MCP_AUTH_TOKEN no longer apply.

Supply credentials through the client environment. Start in the sandbox with read-only tools.

```sh
docker run --rm -i \
  -e EBAY_CLIENT_ID -e EBAY_CLIENT_SECRET -e EBAY_USER_REFRESH_TOKEN \
  -e EBAY_ENVIRONMENT=sandbox -e EBAY_READ_ONLY=true \
  -e EBAY_MCP_TOOLS=sell-inventory \
  ghcr.io/rcamarda390/ebay-mcp:4.2.0-v1
```

The image verifies the tagged commit and its package version 3.0.0. CI tests initialization and tool discovery without network access. Real API calls require eBay connectivity. Review tool families before enabling writes.
