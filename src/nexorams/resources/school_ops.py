"""School operations: the school's whole management system by code.

Admissions, students, classes, attendance, timetables, CBT, results and report cards, fees, messaging, library, transport, hostel
and payroll. Each call is answered by the school's own route with the school's own rules.

    school = nexora.school_ops
    cls = school.post("classes", "", {"name": "JSS 1", "section": "A", "capacity": 40})
    school.resource("students").post("", {"firstName": "Ada", "lastName": "Obi"})
    as_ada = school.as_student(ada_id)
    as_ada.post("cbt", f"exams/{exam_id}/start", {})
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Mapping, Optional
from urllib.parse import quote

if TYPE_CHECKING:
    from .._http import HttpClient


class SchoolOpsResource:
    """Reach every part of the school's management system through the Developer API."""

    def __init__(self, http: HttpClient, act_as_student: Optional[str] = None) -> None:
        self._http = http
        self._act_as_student = act_as_student

    def _url(self, resource: str, path: str = "") -> str:
        rest = str(path or "").lstrip("/")
        base = f"/school-ops/{quote(resource, safe='')}"
        return base + ("/" + "/".join(quote(p, safe="") for p in rest.split("/")) if rest else "")

    def _headers(self, headers: Optional[Mapping[str, str]], act_as_student: Optional[str]) -> dict[str, str]:
        merged = dict(headers or {})
        student = act_as_student or self._act_as_student
        if student:
            merged["X-Act-As-Student"] = student
        return merged

    def catalog(self) -> list[dict[str, Any]]:
        """What can be reached, with the module and the permissions each part needs."""
        return self._http.get("/school-ops")

    def get(self, resource: str, path: str = "", params: Optional[Mapping[str, Any]] = None,
            headers: Optional[Mapping[str, str]] = None, act_as_student: Optional[str] = None) -> Any:
        return self._http.get(self._url(resource, path), params=params, headers=self._headers(headers, act_as_student))

    def post(self, resource: str, path: str = "", body: Any = None, headers: Optional[Mapping[str, str]] = None,
             act_as_student: Optional[str] = None, idempotency_key: Optional[str] = None) -> Any:
        return self._http.post(self._url(resource, path), json_data={} if body is None else body,
                               headers=self._headers(headers, act_as_student), idempotency_key=idempotency_key)

    def put(self, resource: str, path: str = "", body: Any = None, headers: Optional[Mapping[str, str]] = None,
            act_as_student: Optional[str] = None) -> Any:
        return self._http.put(self._url(resource, path), json_data={} if body is None else body,
                              headers=self._headers(headers, act_as_student))

    def patch(self, resource: str, path: str = "", body: Any = None, headers: Optional[Mapping[str, str]] = None,
              act_as_student: Optional[str] = None, idempotency_key: Optional[str] = None) -> Any:
        return self._http.patch(self._url(resource, path), json_data={} if body is None else body,
                                headers=self._headers(headers, act_as_student), idempotency_key=idempotency_key)

    def delete(self, resource: str, path: str = "", headers: Optional[Mapping[str, str]] = None,
               act_as_student: Optional[str] = None) -> Any:
        return self._http.delete(self._url(resource, path), headers=self._headers(headers, act_as_student))

    def as_student(self, student_id: str) -> "SchoolOpsResource":
        """The same calls, run as one student of the school."""
        return SchoolOpsResource(self._http, student_id)

    def resource(self, name: str) -> "_BoundResource":
        """One resource, so a call reads ``students.post('', {...})``."""
        return _BoundResource(self, name)


class _BoundResource:
    def __init__(self, ops: SchoolOpsResource, name: str) -> None:
        self._ops = ops
        self._name = name

    def get(self, path: str = "", params: Optional[Mapping[str, Any]] = None, **kw: Any) -> Any:
        return self._ops.get(self._name, path, params, **kw)

    def post(self, path: str = "", body: Any = None, **kw: Any) -> Any:
        return self._ops.post(self._name, path, body, **kw)

    def put(self, path: str = "", body: Any = None, **kw: Any) -> Any:
        return self._ops.put(self._name, path, body, **kw)

    def patch(self, path: str = "", body: Any = None, **kw: Any) -> Any:
        return self._ops.patch(self._name, path, body, **kw)

    def delete(self, path: str = "", **kw: Any) -> Any:
        return self._ops.delete(self._name, path, **kw)
