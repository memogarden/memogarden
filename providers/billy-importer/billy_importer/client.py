"""HTTP client for Billy's command bridge (`POST /cmd`).

Billy may live on this host, another LAN machine, or a cloud host — the
importer talks only to Billy's HTTP command bridge, never to Billy's
SQLite store files. Billy's bridge currently has no auth; keep `base_url`
localhost-bound until credentials are added.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request


class BillyApiError(Exception):
    """Raised when the Billy bridge is unreachable or rejects a command."""

    def __init__(
        self,
        message: str,
        status_code: int | None = None,
        code: str | None = None,
    ):
        super().__init__(message)
        self.status_code = status_code
        self.code = code


class BillyClient:
    """Thin client over Billy's `{"op": ..., "args": {...}}` wire protocol."""

    def __init__(self, base_url: str, timeout: float = 30.0):
        self._base = base_url.rstrip("/")
        self._timeout = timeout

    # ------------------------------------------------------------------
    # Wire
    # ------------------------------------------------------------------

    def _cmd(self, op: str, args: dict) -> dict:
        body = json.dumps({"op": op, "args": args}).encode("utf-8")
        req = urllib.request.Request(
            f"{self._base}/cmd",
            data=body,
            headers={"content-type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as resp:
                payload = json.load(resp)
        except urllib.error.HTTPError as e:
            detail = str(e)
            err_code = None
            try:
                err_body = json.load(e)
                if isinstance(err_body, dict):
                    detail = err_body.get("error") or detail
                    err_code = err_body.get("code")
            except (ValueError, AttributeError):
                pass
            raise BillyApiError(
                f"{op} failed: {detail}",
                status_code=e.code,
                code=err_code,
            ) from e
        except urllib.error.URLError as e:
            raise BillyApiError(f"{op} failed: {e.reason}") from e
        except (TimeoutError, OSError) as e:
            raise BillyApiError(f"{op} failed: {e}") from e
        except ValueError as e:
            raise BillyApiError(f"{op} failed: invalid JSON response ({e})") from e

        if not isinstance(payload, dict):
            raise BillyApiError(f"{op} failed: unexpected response envelope")
        if not payload.get("ok"):
            raise BillyApiError(
                f"{op} failed: {payload.get('error')}",
                code=payload.get("code"),
            )
        result = payload.get("result")
        if not isinstance(result, dict):
            raise BillyApiError(f"{op} failed: missing result object")
        return result

    # ------------------------------------------------------------------
    # Reads (the only ops the drain uses)
    # ------------------------------------------------------------------

    def health(self) -> dict:
        """Probe GET /health on the Billy bridge."""
        try:
            with urllib.request.urlopen(
                f"{self._base}/health", timeout=self._timeout
            ) as resp:
                payload = json.load(resp)
        except urllib.error.HTTPError as e:
            raise BillyApiError("health failed", status_code=e.code) from e
        except urllib.error.URLError as e:
            raise BillyApiError(f"health failed: {e.reason}") from e
        except (TimeoutError, OSError, ValueError) as e:
            raise BillyApiError(f"health failed: {e}") from e
        if not isinstance(payload, dict):
            raise BillyApiError("health failed: unexpected response")
        return payload

    def delta(
        self,
        cursor: str | None = None,
        limit: int = 500,
        include_deleted: bool = False,
    ) -> dict:
        """Fetch one keyset-paginated inventory delta page from Billy.

        Args:
            cursor: Keyset cursor ``"<updatedAt>|<uid>"`` from a prior page;
                omitted from the request args on the first page.
            limit: Maximum number of transaction rows to return for this page.
            include_deleted: Whether to include soft-deleted rows (default False).

        Returns:
            Parsed result dict containing ``transactions``, ``nextCursor``,
            ``syncCursor``, ``dbEpoch``, ``hasMore``, ``serverTime``, etc.
        """
        args: dict = {
            "limit": int(limit),
            "includeDeleted": bool(include_deleted),
        }
        if cursor is not None:
            args["cursor"] = cursor
        return self._cmd("inventory", args)
