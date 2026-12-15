"""Thin HTTP client for the Business Rescue API. The dashboard contains no business logic:
every figure it shows comes from these calls."""
from typing import Any

import httpx


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


class ApiClient:
    def __init__(self, base_url: str = "http://localhost:8000", http: Any = None, timeout: float = 120.0) -> None:
        # `http` can be any object with .request(); tests inject a FastAPI TestClient.
        self.http = http or httpx.Client(base_url=base_url, timeout=timeout)

    def _call(self, method: str, path: str, **kwargs):
        try:
            response = self.http.request(method, f"/api/v1{path}", **kwargs)
        except Exception as exc:  # connection refused, timeout...
            raise ApiError(0, "unreachable", f"Cannot reach the API: {exc}") from exc
        if response.status_code >= 400:
            try:
                body = response.json()
            except ValueError:
                body = {}
            raise ApiError(response.status_code, body.get("code", "error"), str(body.get("detail", response.text)))
        return response

    def _json(self, method: str, path: str, **kwargs):
        return self._call(method, path, **kwargs).json()

    # system
    def health(self): return self._json("GET", "/health")
    def summary(self): return self._json("GET", "/dashboard/summary")

    # incidents
    def incidents(self, limit: int = 100, offset: int = 0):
        response = self._call("GET", "/incidents", params={"limit": limit, "offset": offset})
        return response.json(), int(response.headers.get("X-Total-Count", 0))
    def incident(self, incident_id: str): return self._json("GET", f"/incidents/{incident_id}")
    def scan(self): return self._json("POST", "/incidents/scan")
    def run(self, incident_id: str, restart: bool = False):
        return self._json("POST", f"/incidents/{incident_id}/run", params={"restart": str(restart).lower()})
    def workflow(self, incident_id: str): return self._json("GET", f"/incidents/{incident_id}/workflow")
    def cross_links(self, incident_id: str): return self._json("GET", f"/incidents/{incident_id}/cross-links")
    def execution(self, incident_id: str): return self._json("GET", f"/incidents/{incident_id}/execution")

    # approvals & communications
    def approvals(self, status: str | None = None):
        return self._json("GET", "/approvals", params={"status": status} if status else None)
    def approve(self, approval_id: str, notes: str = ""):
        return self._json("POST", f"/approvals/{approval_id}/approve", json={"reviewer_notes": notes})
    def reject(self, approval_id: str, reason: str):
        return self._json("POST", f"/approvals/{approval_id}/reject", json={"reason": reason})
    def edit_draft(self, incident_id: str, audience: str, subject: str, body: str, reviewed: bool):
        return self._json("PUT", f"/incidents/{incident_id}/communications/{audience}",
                          json={"subject": subject, "body": body, "reviewed": reviewed})

    # knowledge & audit
    def audit(self, incident_id: str | None = None):
        params = {"order": "asc", "limit": 500}
        if incident_id:
            params["incident_id"] = incident_id
        return self._json("GET", "/audit-logs", params=params)
    def history(self): return self._json("GET", "/knowledge/history", params={"limit": 100})
    def insights(self): return self._json("GET", "/knowledge/insights")

    # demo data
    def trigger(self, scenario_id: str): return self._json("POST", f"/data/trigger-scenario/{scenario_id}")
    def reset(self): return self._json("POST", "/data/reset")
