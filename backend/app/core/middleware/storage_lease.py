"""Pin one storage generation for the entire request, including streamed work."""


class StorageLeaseMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        runtime = scope["app"].state.storage_runtime
        runtime.acquire()
        scope.setdefault("state", {})["storage_runtime"] = runtime
        try:
            await self.app(scope, receive, send)
        finally:
            runtime.release()
