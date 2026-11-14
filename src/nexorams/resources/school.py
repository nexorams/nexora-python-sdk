"""Nexora School Sector Resource.

Provides programmatic access to school-specific endpoints:
students, classes, attendance, and related operations.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Dict, Optional

if TYPE_CHECKING:
    from .._http import HttpClient


class _Students:
    """Sub-resource for /school/students endpoints."""

    def __init__(self, http: HttpClient) -> None:
        self._http = http

    def list(
        self,
        page: int = 1,
        limit: int = 20,
        search: Optional[str] = None,
        status: Optional[str] = None,
        class_id: Optional[str] = None,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """List students with optional filters."""
        params: Dict[str, Any] = {"page": page, "limit": limit}
        if search:
            params["search"] = search
        if status:
            params["status"] = status
        if class_id:
            params["classId"] = class_id
        params.update(kwargs)
        return self._http.get("/school/students", params=params)

    def create(self, data: Dict[str, Any], **kwargs: Any) -> Dict[str, Any]:
        """Create a new student record."""
        return self._http.post("/school/students", json_data=data, **kwargs)


class _Attendance:
    """Sub-resource for /school/attendance endpoints."""

    def __init__(self, http: HttpClient) -> None:
        self._http = http

    def list(
        self,
        page: int = 1,
        limit: int = 20,
        class_id: Optional[str] = None,
        date: Optional[str] = None,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """List attendance records."""
        params: Dict[str, Any] = {"page": page, "limit": limit}
        if class_id:
            params["classId"] = class_id
        if date:
            params["date"] = date
        params.update(kwargs)
        return self._http.get("/school/attendance", params=params)

    def record(self, data: Dict[str, Any], **kwargs: Any) -> Dict[str, Any]:
        """Record attendance."""
        return self._http.post("/school/attendance", json_data=data, **kwargs)


class _Classes:
    """Sub-resource for /school/classes endpoints."""

    def __init__(self, http: HttpClient) -> None:
        self._http = http

    def list(self, page: int = 1, limit: int = 20, **kwargs: Any) -> Dict[str, Any]:
        """List school classes with pagination."""
        params: Dict[str, Any] = {"page": page, "limit": limit}
        params.update(kwargs)
        return self._http.get("/school/classes", params=params)

    def create(self, data: Dict[str, Any], **kwargs: Any) -> Dict[str, Any]:
        """Create a new class."""
        return self._http.post("/school/classes", json_data=data, **kwargs)


class _ReadOnlyList:
    """Shared paginated read-only listing for a /school/<path> endpoint."""

    _path = ""
    _filters: tuple = ()

    def __init__(self, http: HttpClient) -> None:
        self._http = http

    def list(self, page: int = 1, limit: int = 20, **filters: Any) -> Dict[str, Any]:
        """List records (paginated). Unknown filters are passed through as query params."""
        params: Dict[str, Any] = {"page": page, "limit": limit}
        params.update({k: v for k, v in filters.items() if v is not None})
        return self._http.get(self._path, params=params)


class _Teachers(_ReadOnlyList):
    """Sub-resource for /school/teachers (requires the teachers:read scope)."""

    _path = "/school/teachers"


class _Results(_ReadOnlyList):
    """Sub-resource for /school/results — published results only (requires results:read).

    Filters: academicSession, term, studentId.
    """

    _path = "/school/results"


class _Payments(_ReadOnlyList):
    """Sub-resource for /school/payments (requires payments:read).

    Filters: status, academicSession, term.
    """

    _path = "/school/payments"


class _ParentLinks:
    """Sub-resource for /school/parents/links (parent-student relationships)."""

    def __init__(self, http: HttpClient) -> None:
        self._http = http

    def list(
        self,
        page: int = 1,
        limit: int = 20,
        parent_id: Optional[str] = None,
        student_id: Optional[str] = None,
        status: Optional[str] = None,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """List active parent-student links (requires parents:read)."""
        params: Dict[str, Any] = {"page": page, "limit": limit}
        if parent_id:
            params["parentId"] = parent_id
        if student_id:
            params["studentId"] = student_id
        if status:
            params["status"] = status
        params.update(kwargs)
        return self._http.get("/school/parents/links", params=params)

    def create(self, data: Dict[str, Any], **kwargs: Any) -> Dict[str, Any]:
        """Link a student to a parent: {parentId, studentId, relationship?, isPrimaryGuardian?} (requires parents:write)."""
        return self._http.post("/school/parents/links", json_data=data, **kwargs)

    def revoke(self, data: Dict[str, Any], **kwargs: Any) -> Dict[str, Any]:
        """Revoke a link by {linkId} or {parentId, studentId}; the parent loses access to that student at once."""
        return self._http.post("/school/parents/links/revoke", json_data=data, **kwargs)


class _Parents:
    """Sub-resource for /school/parents — Parent Portal accounts (requires parents:read / parents:write).

    Creating a parent never returns a password: Nexora e-mails the parent a one-time activation link.
    """

    def __init__(self, http: HttpClient) -> None:
        self._http = http
        self.links = _ParentLinks(http)

    def list(
        self,
        page: int = 1,
        limit: int = 20,
        search: Optional[str] = None,
        status: Optional[str] = None,
        activation: Optional[str] = None,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """List parent accounts (filters: search, status=active|disabled, activation=pending|activated|expired)."""
        params: Dict[str, Any] = {"page": page, "limit": limit}
        if search:
            params["search"] = search
        if status:
            params["status"] = status
        if activation:
            params["activation"] = activation
        params.update(kwargs)
        return self._http.get("/school/parents", params=params)

    def create(self, data: Dict[str, Any], **kwargs: Any) -> Dict[str, Any]:
        """Create a parent and optionally link children: {firstName, lastName, email, phone, students: [{studentId, relationship}], reuseExisting?}."""
        return self._http.post("/school/parents", json_data=data, **kwargs)


class SchoolResource:
    """Resource for interacting with school sector endpoints via the Developer API."""

    def __init__(self, http: HttpClient) -> None:
        self.students = _Students(http)
        self.attendance = _Attendance(http)
        self.classes = _Classes(http)
        self.teachers = _Teachers(http)
        self.results = _Results(http)
        self.payments = _Payments(http)
        self.parents = _Parents(http)
