"""Build a management system by code, the same way the Cloud builder does on screen.

Test keys only (scopes ``builder:read`` / ``builder:write``); nothing is published.

    result = nexora.cloud.build.apply_template("school", name="Greenfield School")
    app = nexora.cloud.build.app(result["application"]["id"])
    app.create_entity(name="Club", key="club")
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Dict, List, Optional

if TYPE_CHECKING:
    from .._http import HttpClient

BUILD_KINDS = ("forms", "pages", "dashboards", "reports", "workflows", "roles")


class BuildApplication:
    """One application you are building."""

    def __init__(self, http: HttpClient, application_id: str) -> None:
        self._http = http
        self.application_id = application_id

    @property
    def _base(self) -> str:
        return f"/cloud/build/applications/{self.application_id}"

    def get(self) -> Dict[str, Any]:
        return self._http.get(self._base)

    def update(self, **changes: Any) -> Dict[str, Any]:
        return self._http.patch(self._base, json_data=changes)

    def archive(self) -> Dict[str, Any]:
        return self._http.post(f"{self._base}/archive", json_data={})

    def usage(self) -> Dict[str, Any]:
        return self._http.get(f"{self._base}/usage")

    # data model
    def entities(self) -> Any:
        return self._http.get(f"{self._base}/entities")

    def create_entity(self, name: str, key: Optional[str] = None, description: Optional[str] = None) -> Dict[str, Any]:
        body: Dict[str, Any] = {"name": name}
        if key:
            body["key"] = key
        if description:
            body["description"] = description
        return self._http.post(f"{self._base}/entities", json_data=body)

    def add_field(self, entity_key: str, field: Dict[str, Any]) -> Dict[str, Any]:
        return self._http.post(f"{self._base}/entities/{entity_key}/fields", json_data=field)

    def add_relationship(self, entity_key: str, key: str, target_entity_key: str, kind: str = "MANY_TO_ONE",
                         label: Optional[str] = None, required: bool = False) -> Dict[str, Any]:
        body = {"key": key, "targetEntityKey": target_entity_key, "kind": kind, "required": required}
        if label:
            body["label"] = label
        return self._http.post(f"{self._base}/entities/{entity_key}/relationships", json_data=body)

    def commit(self, entity_key: str, acknowledge_risks: bool = False) -> Dict[str, Any]:
        """A change stays a draft until it is committed."""
        return self._http.post(f"{self._base}/entities/{entity_key}/commit", json_data={"acknowledgeRisks": acknowledge_risks})

    # forms, pages, dashboards, reports, workflows, roles
    def list(self, kind: str) -> Any:
        return self._http.get(f"{self._base}/{kind}")

    def create(self, kind: str, **input: Any) -> Dict[str, Any]:
        return self._http.post(f"{self._base}/{kind}", json_data=input)

    def read(self, kind: str, key: str) -> Dict[str, Any]:
        return self._http.get(f"{self._base}/{kind}/{key}")

    def change(self, kind: str, key: str, **input: Any) -> Dict[str, Any]:
        return self._http.put(f"{self._base}/{kind}/{key}", json_data=input)

    def remove(self, kind: str, key: str) -> Dict[str, Any]:
        return self._http.delete(f"{self._base}/{kind}/{key}")

    def generate(self, kind: str, **input: Any) -> Dict[str, Any]:
        """Generate the standard form / list page of an entity (kind 'forms' or 'pages')."""
        return self._http.post(f"{self._base}/{kind}/generate", json_data=input)

    def navigation(self) -> Dict[str, Any]:
        return self._http.get(f"{self._base}/navigation")

    def save_navigation(self, **input: Any) -> Dict[str, Any]:
        return self._http.put(f"{self._base}/navigation", json_data=input)

    # the website (draft only: going live is a deliberate step in the Developer Portal)
    def site_catalogue(self) -> Dict[str, Any]:
        return self._http.get(f"{self._base}/site/catalogue")

    def site(self) -> Dict[str, Any]:
        return self._http.get(f"{self._base}/site")

    def apply_site_template(self, key: str) -> Dict[str, Any]:
        return self._http.post(f"{self._base}/site/template", json_data={"key": key})

    def save_site(self, **input: Any) -> Dict[str, Any]:
        """Save the draft: blocks, theme, seo and expectedRevision (the revision you read)."""
        return self._http.put(f"{self._base}/site", json_data=input)

    def site_enquiries(self) -> Dict[str, Any]:
        return self._http.get(f"{self._base}/site/enquiries")

    # the assembled definition
    def definition(self) -> Dict[str, Any]:
        return self._http.get(f"{self._base}/definition")

    def validate(self) -> Dict[str, Any]:
        return self._http.post(f"{self._base}/definition/validate", json_data={})

    def blueprint(self) -> Dict[str, Any]:
        """The portable blueprint of this application."""
        return self._http.get(f"{self._base}/blueprint")

    # sandbox
    def sandbox(self) -> Dict[str, Any]:
        return self._http.get(f"{self._base}/sandbox")

    def provision_sandbox(self) -> Dict[str, Any]:
        return self._http.post(f"{self._base}/sandbox", json_data={})


class CloudBuildResource:
    def __init__(self, http: HttpClient) -> None:
        self._http = http

    def templates(self) -> List[Dict[str, Any]]:
        """Starter templates: school, hospital, hotel, pharmacy, company, blank."""
        return self._http.get("/cloud/build/templates")

    def apply_template(self, key: str, name: Optional[str] = None, description: Optional[str] = None, slug: Optional[str] = None) -> Dict[str, Any]:
        body = {k: v for k, v in {"name": name, "description": description, "slug": slug}.items() if v}
        return self._http.post(f"/cloud/build/templates/{key}/apply", json_data=body)

    def limits(self) -> Dict[str, Any]:
        """What your plan allows (applications, entities per application, fields, roles ...)."""
        return self._http.get("/cloud/build/limits")

    def applications(self) -> Any:
        return self._http.get("/cloud/build/applications")

    def create(self, name: str, **input: Any) -> Dict[str, Any]:
        return self._http.post("/cloud/build/applications", json_data={"name": name, **input})

    def app(self, application_id: str) -> BuildApplication:
        return BuildApplication(self._http, application_id)

    def inspect_blueprint(self, **input: Any) -> Dict[str, Any]:
        """Whole-application import: inspect first (nothing is written), then import with the plan token."""
        return self._http.post("/cloud/build/blueprints/inspect", json_data=input)

    def import_blueprint(self, **input: Any) -> Dict[str, Any]:
        return self._http.post("/cloud/build/blueprints/import", json_data=input)
