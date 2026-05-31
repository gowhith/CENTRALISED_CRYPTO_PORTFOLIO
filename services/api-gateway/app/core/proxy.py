"""
HTTP Proxy for forwarding requests to internal services.
"""
from typing import Optional, Dict, Any
import httpx
from fastapi import Request, Response, HTTPException, status


class ServiceProxy:
    """Proxy for forwarding requests to internal services."""

    def __init__(self, timeout: float = 30.0):
        self.timeout = timeout

    async def forward_request(
        self,
        request: Request,
        target_url: str,
        path: str,
        additional_headers: Optional[Dict[str, str]] = None
    ) -> Response:
        """Forward a request to a target service."""
        # Build target URL
        url = f"{target_url}{path}"
        if request.url.query:
            url = f"{url}?{request.url.query}"

        # Copy headers
        headers = dict(request.headers)
        headers.pop("host", None)  # Remove host header

        # Add additional headers (like X-Request-ID)
        if additional_headers:
            headers.update(additional_headers)

        # Get request body
        body = await request.body()

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                response = await client.request(
                    method=request.method,
                    url=url,
                    headers=headers,
                    content=body
                )

                # Return response
                return Response(
                    content=response.content,
                    status_code=response.status_code,
                    headers=dict(response.headers),
                    media_type=response.headers.get("content-type")
                )

            except httpx.TimeoutException:
                raise HTTPException(
                    status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                    detail="Request to internal service timed out"
                )
            except httpx.RequestError as e:
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail=f"Failed to contact internal service: {str(e)}"
                )


proxy = ServiceProxy()
