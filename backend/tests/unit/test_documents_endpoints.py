import io
import uuid
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

import app.api.v1.documents as documents_endpoint
from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.main import app
from app.models.chunk import Chunk
from app.models.document import Document
from app.models.user import User


def _make_user(role: str) -> User:
    return User(
        id=uuid.uuid4(),
        email=f"{role}@vaultrag.io",
        password_hash="mock_hash",
        role=role,
        is_active=True,
        created_at=datetime.now(UTC),
    )


def _mock_scalar_result(value: object) -> MagicMock:
    res = MagicMock()
    res.scalar_one.return_value = value
    res.scalar_one_or_none.return_value = value
    return res


def _mock_scalars_result(items: list[object]) -> MagicMock:
    res = MagicMock()
    res.scalars.return_value.all.return_value = items
    return res


@pytest.mark.asyncio
async def test_upload_document_sanitizes_filename_and_queues_ingestion(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    admin = _make_user("admin")
    mock_db = AsyncMock()
    mock_db.add = MagicMock()
    mock_db.refresh.side_effect = lambda obj: setattr(obj, "upload_ts", datetime.now(UTC))

    bg_mock = MagicMock()
    monkeypatch.setattr(documents_endpoint, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(documents_endpoint, "run_ingestion_background", bg_mock)

    app.dependency_overrides[get_current_user] = lambda: admin
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                "/api/v1/documents",
                files={"file": ("../../etc/passwd.txt", io.BytesIO(b"Internal engineering policy"), "text/plain")},
                data={"tags": '{"department": "Engineering"}'},
            )
        assert response.status_code == 201
        data = response.json()
        assert data["original_name"] == "passwd.txt"
        assert data["tags"] == {"department": "Engineering"}
        assert data["status"] == "pending"
        assert data["filename"].endswith(".txt")
        assert "/" not in data["filename"]
        bg_mock.assert_called_once()
        mock_db.commit.assert_awaited_once()
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_upload_document_rejects_invalid_tags(monkeypatch: pytest.MonkeyPatch) -> None:
    admin = _make_user("admin")
    mock_db = AsyncMock()

    app.dependency_overrides[get_current_user] = lambda: admin
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            bad_json = await client.post(
                "/api/v1/documents",
                files={"file": ("policy.txt", io.BytesIO(b"Clean body"), "text/plain")},
                data={"tags": "not-json"},
            )
            bad_type = await client.post(
                "/api/v1/documents",
                files={"file": ("policy.txt", io.BytesIO(b"Clean body"), "text/plain")},
                data={"tags": '{"department": 123}'},
            )
        assert bad_json.status_code == 400
        assert bad_type.status_code == 400
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_upload_document_forbidden_for_non_admin() -> None:
    hr_user = _make_user("hr_manager")
    mock_db = AsyncMock()

    app.dependency_overrides[get_current_user] = lambda: hr_user
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                "/api/v1/documents",
                files={"file": ("policy.txt", io.BytesIO(b"Clean body"), "text/plain")},
            )
        assert response.status_code == 403
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_list_documents_enforces_department_and_status_filters() -> None:
    standard_user = _make_user("user")
    eng_doc = Document(
        id=uuid.uuid4(),
        filename="eng.txt",
        original_name="eng.txt",
        file_size=128,
        mime_type="text/plain",
        upload_ts=datetime.now(UTC),
        uploader_id=standard_user.id,
        tags={"department": "Engineering"},
        status="indexed",
        chunk_count=3,
    )

    mock_db = AsyncMock()
    mock_db.execute.side_effect = [
        _mock_scalar_result(1),
        _mock_scalars_result([eng_doc]),
    ]

    app.dependency_overrides[get_current_user] = lambda: standard_user
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/api/v1/documents?page=1&page_size=20")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert data["items"][0]["original_name"] == "eng.txt"

        count_stmt = str(mock_db.execute.call_args_list[0].args[0])
        assert "documents.deleted_at IS NULL" in count_stmt
        assert "documents.status =" in count_stmt
        assert "IN" in count_stmt
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_get_document_returns_404_when_unauthorized_or_missing() -> None:
    standard_user = _make_user("user")
    mock_db = AsyncMock()
    mock_db.execute.side_effect = [_mock_scalar_result(None)]

    app.dependency_overrides[get_current_user] = lambda: standard_user
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get(f"/api/v1/documents/{uuid.uuid4()}")
        assert response.status_code == 404
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_delete_document_purges_stores_disk_and_commits(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    admin = _make_user("admin")
    doc_id = uuid.uuid4()
    disk_file = tmp_path / f"{doc_id}.txt"
    disk_file.write_text("sensitive")

    doc = Document(
        id=doc_id,
        filename=f"{doc_id}.txt",
        original_name="sensitive.txt",
        file_size=9,
        mime_type="text/plain",
        upload_ts=datetime.now(UTC),
        uploader_id=admin.id,
        tags={"department": "HR"},
        status="indexed",
        chunk_count=1,
    )

    mock_db = AsyncMock()
    mock_db.add = MagicMock()
    mock_db.execute.side_effect = [_mock_scalar_result(doc), MagicMock()]

    qdrant_del = AsyncMock()
    es_del = AsyncMock()
    monkeypatch.setattr(documents_endpoint, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(documents_endpoint.qdrant_service, "delete_document_chunks", qdrant_del)
    monkeypatch.setattr(documents_endpoint.elasticsearch_service, "delete_document_chunks", es_del)

    app.dependency_overrides[get_current_user] = lambda: admin
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.delete(f"/api/v1/documents/{doc_id}")
        assert response.status_code == 204
        assert doc.status == "deleted"
        assert doc.deleted_at is not None
        assert not disk_file.exists()
        qdrant_del.assert_awaited_once_with(doc_id)
        es_del.assert_awaited_once_with(doc_id)
        mock_db.commit.assert_awaited_once()
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_list_document_chunks_admin_and_forbidden() -> None:
    admin = _make_user("admin")
    standard_user = _make_user("user")
    doc_id = uuid.uuid4()
    chunk = Chunk(
        id=uuid.uuid4(),
        document_id=doc_id,
        chunk_index=0,
        text_redacted="<PERSON_1> is eligible for 15 days leave.",
        page_number=1,
        section="Leave Policy",
        token_count=9,
    )

    mock_db = AsyncMock()
    mock_db.execute.side_effect = [
        _mock_scalar_result(doc_id),
        _mock_scalars_result([chunk]),
        _mock_scalar_result(None),
    ]

    app.dependency_overrides[get_current_user] = lambda: admin
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ok_resp = await client.get(f"/api/v1/documents/{doc_id}/chunks")
            missing_resp = await client.get(f"/api/v1/documents/{uuid.uuid4()}/chunks")
        assert ok_resp.status_code == 200
        assert ok_resp.json()["chunks"][0]["text_redacted"] == chunk.text_redacted
        assert missing_resp.status_code == 404
    finally:
        app.dependency_overrides.clear()

    app.dependency_overrides[get_current_user] = lambda: standard_user
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            forbidden_resp = await client.get(f"/api/v1/documents/{doc_id}/chunks")
        assert forbidden_resp.status_code == 403
    finally:
        app.dependency_overrides.clear()
