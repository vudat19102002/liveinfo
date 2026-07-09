from __future__ import annotations

import asyncio
import importlib.util
from pathlib import Path

import openpyxl
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.core.db import Base
from src.core.db import get_db_session
from src.core.models.content_filter import ContentFilter
from src.core.models.editorial_rule import EditorialRule
from src.core.models.filter_template import FilterTemplate
from src.core.models.filter_template_rule import FilterTemplateRule
from src.core.models.job_run import JobRun
from src.core.models.package import Package
from src.core.models.package_setup_review import PackageSetupReview
from src.core.models.package_source import PackageSource
from src.core.models.priority_rule import PriorityRule
from src.core.models.publish_output import PublishOutput
from src.core.models.processed_article import ProcessedArticle
from src.core.models.raw_article import RawArticle
from src.main import app as fastapi_app

_migration_path = Path(__file__).resolve().parents[1] / "alembic" / "versions" / "20260406_0002_control_plane_schema.py"
_migration_spec = importlib.util.spec_from_file_location("migration_20260406_0002_control_plane_schema", _migration_path)
assert _migration_spec is not None and _migration_spec.loader is not None
migration_20260406_0002_control_plane_schema = importlib.util.module_from_spec(_migration_spec)
_migration_spec.loader.exec_module(migration_20260406_0002_control_plane_schema)

_migration_0003_path = Path(__file__).resolve().parents[1] / "alembic" / "versions" / "20260406_0003_processed_article_warning_flags.py"
_migration_0003_spec = importlib.util.spec_from_file_location(
    "migration_20260406_0003_processed_article_warning_flags",
    _migration_0003_path,
)
assert _migration_0003_spec is not None and _migration_0003_spec.loader is not None
migration_20260406_0003_processed_article_warning_flags = importlib.util.module_from_spec(_migration_0003_spec)
_migration_0003_spec.loader.exec_module(migration_20260406_0003_processed_article_warning_flags)

_migration_0008_path = (
    Path(__file__).resolve().parents[1]
    / "alembic"
    / "versions"
    / "20260414_0008_add_processed_article_failure_metadata.py"
)
_migration_0008_spec = importlib.util.spec_from_file_location(
    "migration_20260414_0008_add_processed_article_failure_metadata",
    _migration_0008_path,
)
assert _migration_0008_spec is not None and _migration_0008_spec.loader is not None
migration_20260414_0008_add_processed_article_failure_metadata = importlib.util.module_from_spec(_migration_0008_spec)
_migration_0008_spec.loader.exec_module(migration_20260414_0008_add_processed_article_failure_metadata)


@pytest.fixture
async def session() -> AsyncSession:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as db_session:
        yield db_session

    await engine.dispose()


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture()
async def session_factory(tmp_path: Path):
    db_url = f"sqlite+aiosqlite:///{tmp_path/'test.db'}"
    engine = create_async_engine(db_url, echo=False, future=True)
    async_session = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield async_session
    await engine.dispose()


@pytest.fixture()
async def client(session_factory):
    async def _override_db():
        async with session_factory() as db_session:
            yield db_session

    app: FastAPI = fastapi_app
    app.dependency_overrides[get_db_session] = _override_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac
    app.dependency_overrides.clear()


def build_field_excel(path: Path, rows: list[tuple]) -> Path:
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.append(["STT", "Linh vuc", "Mo ta", "Nguon thong tin"])
    for idx, name, description, source_url in rows:
        sheet.append([idx, name, description, source_url])
    file_path = path if path.suffix else path / "fields.xlsx"
    file_path.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(file_path)
    return file_path


@pytest.mark.asyncio
async def test_import_fields_excel_supports_new_columns(client: AsyncClient, session_factory, tmp_path: Path) -> None:
    file_path = build_field_excel(
        tmp_path / "fields.xlsx",
        [(1, "Thoi su", "Tin nong trong 24h", "https://vnexpress.net/rss/tin-moi-nhat.rss")],
    )

    response = await client.post("/fields/import-excel", params={"file_path": str(file_path)})
    assert response.status_code == 200
    payload = response.json()
    assert payload["imported"] == 1
    assert payload["sources_created"] == 1

    async with session_factory() as session:
        stored_packages = (await session.scalars(select(Package))).all()
        assert len(stored_packages) == 1
        assert stored_packages[0].name == "Thoi su"
        assert stored_packages[0].description == "Tin nong trong 24h"

        stored_sources = (await session.scalars(select(PackageSource))).all()
        assert len(stored_sources) == 1
        assert stored_sources[0].source_url == "https://vnexpress.net/rss/tin-moi-nhat.rss"
        assert stored_sources[0].source_name == "Thoi su"


@pytest.mark.asyncio
async def test_fields_crud_uses_field_facing_routes(client: AsyncClient, session_factory) -> None:
    create_response = await client.post(
        "/fields/",
        json={
            "name": "Kinh doanh",
            "description": "Tin kinh doanh hang ngay",
            "keywords": "thi truong,doanh nghiep",
            "collect_schedule": "0 */2 * * *",
            "process_schedule": "15 */2 * * *",
            "publish_schedule": "30 7 * * *",
            "output_folder": "kinh-doanh",
            "test_group_chat_id": "-100555",
            "top_n_per_cycle": 7,
            "minimum_priority_score": 80,
            "collection_window_hours": 12,
            "is_paused": False,
            "is_active": True,
        },
    )
    assert create_response.status_code == 200
    created = create_response.json()
    field_id = created["id"]
    assert created["name"] == "Kinh doanh"
    assert created["description"] == "Tin kinh doanh hang ngay"
    assert created["output_folder"] == "kinh-doanh"
    assert created["top_n_per_cycle"] == 7
    assert created["minimum_priority_score"] == 80
    assert created["collection_window_hours"] == 12
    assert created["is_active"] is False
    assert created["is_paused"] is False
    assert created["status"] == "inactive"

    list_response = await client.get("/fields/")
    assert list_response.status_code == 200
    fields = list_response.json()
    assert len(fields) == 1
    assert fields[0]["id"] == field_id
    assert fields[0]["name"] == "Kinh doanh"
    assert fields[0]["description"] == "Tin kinh doanh hang ngay"
    assert fields[0]["status"] == "inactive"

    patch_response = await client.patch(
        f"/fields/{field_id}",
        json={
            "description": "Tin kinh doanh cap nhat",
            "output_folder": "kinh-doanh-moi",
            "top_n_per_cycle": 9,
            "is_paused": True,
        },
    )
    assert patch_response.status_code == 200
    updated = patch_response.json()
    assert updated["id"] == field_id
    assert updated["name"] == "Kinh doanh"
    assert updated["description"] == "Tin kinh doanh cap nhat"
    assert updated["output_folder"] == "kinh-doanh-moi"
    assert updated["top_n_per_cycle"] == 9
    assert updated["is_paused"] is True

    async with session_factory() as session:
        stored_package = await session.get(Package, field_id)
        assert stored_package is not None
        assert stored_package.description == "Tin kinh doanh cap nhat"
        assert stored_package.output_folder == "kinh-doanh-moi"
        assert stored_package.top_n_per_cycle == 9
        assert stored_package.is_paused is True
        assert stored_package.is_active is False


@pytest.mark.asyncio
async def test_fields_patch_rejects_null_name_and_description(client: AsyncClient) -> None:
    create_response = await client.post(
        "/fields/",
        json={
            "name": "Cong nghe",
            "description": "Tin cong nghe",
        },
    )
    assert create_response.status_code == 200
    field_id = create_response.json()["id"]

    null_name_response = await client.patch(f"/fields/{field_id}", json={"name": None})
    assert null_name_response.status_code == 400
    assert "name cannot be null" in null_name_response.json()["detail"]

    null_description_response = await client.patch(f"/fields/{field_id}", json={"description": None})
    assert null_description_response.status_code == 400
    assert "description cannot be null" in null_description_response.json()["detail"]


@pytest.mark.asyncio
async def test_fields_import_preserves_existing_source_metadata_on_reimport(client: AsyncClient, session_factory, tmp_path: Path) -> None:
    first_file = build_field_excel(
        tmp_path / "first.xlsx",
        [(1, "Van hoa", "Tin van hoa", "https://example.com/rss/van-hoa.rss")],
    )
    second_file = build_field_excel(
        tmp_path / "second.xlsx",
        [(1, "Van hoa", "Tin van hoa cap nhat", "https://example.com/rss/van-hoa.rss")],
    )

    first_response = await client.post("/fields/import-excel", params={"file_path": str(first_file)})
    assert first_response.status_code == 200
    assert first_response.json() == {"imported": 1, "sources_created": 1}

    async with session_factory() as session:
        stored_source = (await session.scalars(select(PackageSource))).one()
        stored_source.source_name = "Nguon duoc chinh sua"
        stored_source.fetch_method = "manual"
        stored_source.priority_weight = 11
        stored_source.health_status = "degraded"
        stored_source.discovered_by_ai = True
        stored_source.is_active = False
        await session.commit()

    second_response = await client.post("/fields/import-excel", params={"file_path": str(second_file)})
    assert second_response.status_code == 200
    assert second_response.json() == {"imported": 1, "sources_created": 0}

    async with session_factory() as session:
        stored_source = (await session.scalars(select(PackageSource))).one()
        assert stored_source.source_name == "Nguon duoc chinh sua"
        assert stored_source.fetch_method == "manual"
        assert stored_source.priority_weight == 11
        assert stored_source.health_status == "degraded"
        assert stored_source.discovered_by_ai is True
        assert stored_source.is_active is False


@pytest.mark.asyncio
async def test_field_schema_supports_control_plane_tables_and_columns(session: AsyncSession) -> None:
    package = Package(
        name="Thoi su nong",
        description="Tin thoi su trong 24h",
        collect_schedule="*/15 * * * *",
        process_schedule="0 * * * *",
        publish_schedule="0 7 * * *",
        output_folder="thoi-su",
        test_group_chat_id="-100123",
        top_n_per_cycle=5,
        minimum_priority_score=70,
        collection_window_hours=24,
        setup_score=88,
        is_paused=False,
    )
    session.add(package)
    await session.flush()

    template = FilterTemplate(
        template_name="Mau loc thoi su",
        template_key="news_filter",
        template_description="Bo loc co ban cho thoi su",
        is_active=True,
    )
    session.add(template)
    await session.flush()

    session.add_all(
        [
            ContentFilter(
                package_id=package.id,
                source_template_id=template.id,
                rule_name="Khong chong pha nha nuoc",
                severity="hard_block",
                instruction_text="Loai bo noi dung xuyen tac, da kich",
                examples_positive="Tin chinh thong",
                examples_negative="Noi dung xuyen tac",
                is_active=True,
                sort_order=1,
            ),
            PriorityRule(
                package_id=package.id,
                rule_name="Uu tien tin nong",
                instruction_text="Tang diem cho tin moi va quan trong",
                weight=10,
                is_active=True,
                sort_order=1,
            ),
            EditorialRule(
                package_id=package.id,
                rule_name="Giong doc tin",
                instruction_text="Viet ngan gon, ro rang",
                style_type="news",
                is_active=True,
                sort_order=1,
            ),
            FilterTemplateRule(
                filter_template_id=template.id,
                rule_name="Template rule",
                severity="soft_warning",
                instruction_text="Canh bao noi dung co nhieu khau hieu",
                examples_positive=None,
                examples_negative=None,
                is_active=True,
                sort_order=1,
            ),
            PackageSetupReview(
                package_id=package.id,
                setup_score=88,
                issues=["Thieu nguon chinh"],
                suggestions=["Them RSS chinh thong"],
                reviewed_at=None,
                ai_model="claude-3-5-sonnet-latest",
            ),
            JobRun(
                package_id=package.id,
                job_type="collect",
                status="running",
                started_at=None,
                finished_at=None,
                details_json={"batch": 1},
            ),
        ]
    )
    session.add(
        PackageSource(
            package_id=package.id,
            source_type="rss",
            source_url="https://example.com/rss",
            source_name="RSS chinh",
            source_base_url="https://example.com",
            source_entrypoint_url="https://example.com/rss",
            source_account_id="acct-1",
            fetch_method="rss",
            priority_weight=5,
            health_status="healthy",
            last_success_at=None,
            last_failure_at=None,
            discovered_by_ai=False,
            is_active=True,
        )
    )
    session.add(
        RawArticle(
            title="Bai viet goc",
            url="https://example.com/article-1",
            canonical_url="https://example.com/article-1",
            raw_content="<p>Noi dung goc</p>",
            raw_html="<p>Noi dung goc</p>",
            raw_json={"title": "Bai viet goc"},
            raw_text="Noi dung goc",
            normalized_text="Noi dung goc",
            acquisition_method="rss_fetch",
            fetch_status="fetched",
            normalization_status="normalized",
            published_at=None,
            source="RSS chinh",
            source_type="rss",
            package_ids=[package.id],
            metadata_json={},
        )
    )

    await session.commit()

    job_run = (await session.execute(select(JobRun))).scalars().first()
    assert job_run is not None

    publish_output = PublishOutput(
        package_id=package.id,
        job_run_id=job_run.id,
        output_folder="thoi-su",
        output_filename="package_1.xml",
        output_path="/tmp/package_1.xml",
        record_count=1,
        generated_at=None,
        published_at=None,
    )
    session.add(publish_output)
    await session.commit()

    stored = await session.get(Package, package.id)
    assert stored is not None
    assert stored.output_folder == "thoi-su"
    assert stored.test_group_chat_id == "-100123"
    assert stored.top_n_per_cycle == 5
    assert stored.minimum_priority_score == 70
    assert stored.collection_window_hours == 24
    assert stored.process_schedule == "0 * * * *"
    assert stored.publish_schedule == "0 7 * * *"
    assert stored.setup_score == 88
    assert stored.is_paused is False

    table_names = await session.run_sync(lambda sync_session: inspect(sync_session.get_bind()).get_table_names())
    assert {
        "content_filters",
        "priority_rules",
        "editorial_rules",
        "filter_templates",
        "filter_template_rules",
        "package_setup_reviews",
        "job_runs",
        "publish_outputs",
    }.issubset(set(table_names))

    package_columns = set(
        await session.run_sync(
            lambda sync_session: [column["name"] for column in inspect(sync_session.get_bind()).get_columns("packages")]
        )
    )
    assert {
        "output_folder",
        "test_group_chat_id",
        "top_n_per_cycle",
        "minimum_priority_score",
        "collection_window_hours",
        "process_schedule",
        "publish_schedule",
        "setup_score",
        "is_paused",
    }.issubset(package_columns)

    source_columns = set(
        await session.run_sync(
            lambda sync_session: [column["name"] for column in inspect(sync_session.get_bind()).get_columns("package_sources")]
        )
    )
    assert {
        "source_base_url",
        "source_entrypoint_url",
        "source_account_id",
        "fetch_method",
        "priority_weight",
        "health_status",
        "last_success_at",
        "last_failure_at",
    }.issubset(source_columns)

    article_columns = set(
        await session.run_sync(
            lambda sync_session: [column["name"] for column in inspect(sync_session.get_bind()).get_columns("raw_articles")]
        )
    )
    assert {
        "canonical_url",
        "raw_html",
        "raw_json",
        "raw_text",
        "normalized_text",
        "acquisition_method",
        "fetch_status",
        "normalization_status",
    }.issubset(article_columns)

    content_filter = (await session.execute(select(ContentFilter))).scalars().first()
    assert content_filter is not None
    assert content_filter.rule_name == "Khong chong pha nha nuoc"


def _create_initial_schema(connection) -> None:
    connection.exec_driver_sql(
        """
        CREATE TABLE packages (
            id INTEGER PRIMARY KEY,
            name VARCHAR(255) NOT NULL UNIQUE,
            description TEXT NOT NULL,
            keywords TEXT,
            collect_schedule VARCHAR(100),
            publish_time VARCHAR(20),
            length_requirement INTEGER,
            apply_standards BOOLEAN NOT NULL DEFAULT 0,
            is_active BOOLEAN NOT NULL DEFAULT 1,
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL
        )
        """
    )
    connection.exec_driver_sql(
        """
        CREATE TABLE package_sources (
            id INTEGER PRIMARY KEY,
            package_id INTEGER NOT NULL,
            source_type VARCHAR(50) NOT NULL,
            source_url VARCHAR(1024) NOT NULL,
            source_name VARCHAR(255),
            discovered_by_ai BOOLEAN NOT NULL DEFAULT 0,
            is_active BOOLEAN NOT NULL DEFAULT 1,
            created_at DATETIME NOT NULL,
            CONSTRAINT uq_package_sources_pkg_url UNIQUE (package_id, source_url),
            CONSTRAINT ck_package_sources_source_type CHECK (
                source_type in ('rss','twitter','bluesky','newdatas','ai_discovered')
            ),
            FOREIGN KEY(package_id) REFERENCES packages(id) ON DELETE CASCADE
        )
        """
    )
    connection.exec_driver_sql(
        """
        CREATE TABLE raw_articles (
            id INTEGER PRIMARY KEY,
            title VARCHAR(500) NOT NULL,
            url VARCHAR(2048) NOT NULL UNIQUE,
            raw_content TEXT NOT NULL,
            published_at DATETIME,
            source VARCHAR(255),
            source_type VARCHAR(50),
            package_ids JSON NOT NULL,
            metadata JSON NOT NULL,
            collected_at DATETIME NOT NULL
        )
        """
    )
    connection.exec_driver_sql(
        """
        CREATE TABLE user_standards (
            id INTEGER PRIMARY KEY,
            package_id INTEGER NOT NULL,
            standard_text TEXT NOT NULL,
            is_active BOOLEAN NOT NULL DEFAULT 1,
            version INTEGER NOT NULL DEFAULT 1,
            created_at DATETIME NOT NULL,
            FOREIGN KEY(package_id) REFERENCES packages(id) ON DELETE CASCADE
        )
        """
    )
    connection.exec_driver_sql(
        """
        CREATE TABLE processed_articles (
            id INTEGER PRIMARY KEY,
            raw_article_id INTEGER NOT NULL,
            package_id INTEGER NOT NULL,
            summary TEXT NOT NULL,
            edited_content TEXT NOT NULL,
            status VARCHAR(30) NOT NULL DEFAULT 'pending_review',
            standards_checked BOOLEAN NOT NULL DEFAULT 0,
            standards_passed BOOLEAN,
            reject_reason TEXT,
            length_chars INTEGER,
            created_at DATETIME NOT NULL,
            approved_at DATETIME,
            published_at DATETIME,
            FOREIGN KEY(raw_article_id) REFERENCES raw_articles(id) ON DELETE CASCADE,
            FOREIGN KEY(package_id) REFERENCES packages(id) ON DELETE CASCADE
        )
        """
    )


def test_control_plane_migration_uses_portable_defaults_and_round_trips_schema_on_sqlite() -> None:
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as connection:
        _create_initial_schema(connection)
        connection.exec_driver_sql(
            "INSERT INTO packages (id, name, description, apply_standards, is_active, created_at, updated_at) "
            "VALUES (1, 'Field', 'Desc', 0, 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
        )

        context = MigrationContext.configure(connection)
        with Operations.context(context):
            migration_20260406_0002_control_plane_schema.upgrade()

        inspector = inspect(connection)
        table_names = set(inspector.get_table_names())
        assert "filter_template_rules" in table_names

        column_names = {column["name"] for column in inspector.get_columns("filter_template_rules")}
        assert {"id", "filter_template_id", "rule_name", "severity", "instruction_text"}.issubset(column_names)

        connection.exec_driver_sql(
            "INSERT INTO package_setup_reviews (package_id, setup_score, ai_model, reviewed_at, created_at) "
            "VALUES (1, 88, 'claude-3-5-sonnet-latest', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
        )
        setup_row = connection.exec_driver_sql(
            "SELECT issues, suggestions FROM package_setup_reviews WHERE package_id = 1"
        ).first()
        assert setup_row is not None
        assert setup_row[0] == "[]"
        assert setup_row[1] == "[]"

        connection.exec_driver_sql(
            "INSERT INTO job_runs (package_id, job_type, status, created_at) "
            "VALUES (1, 'collect', 'queued', CURRENT_TIMESTAMP)"
        )
        job_row = connection.exec_driver_sql(
            "SELECT details_json FROM job_runs WHERE package_id = 1"
        ).first()
        assert job_row is not None
        assert job_row[0] == "{}"

        with Operations.context(MigrationContext.configure(connection)):
            migration_20260406_0002_control_plane_schema.downgrade()
        downgraded_table_names = set(inspect(connection).get_table_names())
        assert "filter_template_rules" not in downgraded_table_names
        assert "package_setup_reviews" not in downgraded_table_names
        assert "job_runs" not in downgraded_table_names
        assert "publish_outputs" not in downgraded_table_names

        downgraded_package_columns = {column["name"] for column in inspect(connection).get_columns("packages")}
        assert "output_folder" not in downgraded_package_columns
        assert "top_n_per_cycle" not in downgraded_package_columns
        assert "is_paused" not in downgraded_package_columns


def test_processed_article_retryable_has_matching_orm_and_db_defaults() -> None:
    column = ProcessedArticle.__table__.c.retryable

    assert column.default is not None
    assert column.default.arg is False
    assert column.server_default is not None


def test_processed_article_failure_metadata_migration_backfills_retryable_on_sqlite() -> None:
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as connection:
        _create_initial_schema(connection)
        connection.exec_driver_sql(
            """
            INSERT INTO processed_articles (
                id, raw_article_id, package_id, summary, edited_content, status,
                standards_checked, standards_passed, reject_reason, length_chars, created_at
            ) VALUES (
                1, 1, 1, 'Tom tat', 'Noi dung', 'pending_review',
                1, 1, NULL, 8, CURRENT_TIMESTAMP
            )
            """
        )

        with Operations.context(MigrationContext.configure(connection)):
            migration_20260414_0008_add_processed_article_failure_metadata.upgrade()

        columns = {column["name"] for column in inspect(connection).get_columns("processed_articles")}
        assert {"failure_stage", "failure_code", "failure_message", "failed_at", "retryable"}.issubset(columns)

        row = connection.exec_driver_sql(
            """
            SELECT failure_stage, failure_code, failure_message, failed_at, retryable
            FROM processed_articles
            WHERE id = 1
            """
        ).first()
        assert row is not None
        assert row[0] is None
        assert row[1] is None
        assert row[2] is None
        assert row[3] is None
        assert row[4] == 0

        with Operations.context(MigrationContext.configure(connection)):
            migration_20260414_0008_add_processed_article_failure_metadata.downgrade()

        downgraded_columns = {column["name"] for column in inspect(connection).get_columns("processed_articles")}
        assert "failure_stage" not in downgraded_columns
        assert "failure_code" not in downgraded_columns
        assert "failure_message" not in downgraded_columns
        assert "failed_at" not in downgraded_columns
        assert "retryable" not in downgraded_columns


@pytest.mark.asyncio
async def test_deleting_job_run_preserves_publish_output(session: AsyncSession) -> None:
    package = Package(name="Bao ton lich su", description="Mo ta")
    session.add(package)
    await session.flush()

    job_run = JobRun(
        package_id=package.id,
        job_type="publish",
        status="queued",
        details_json={},
    )
    session.add(job_run)
    await session.flush()

    publish_output = PublishOutput(
        package_id=package.id,
        job_run_id=job_run.id,
        output_folder="bao-ton-lich-su",
        output_filename="package_1.xml",
        output_path="/tmp/package_1.xml",
        record_count=1,
        generated_at=None,
        published_at=None,
    )
    session.add(publish_output)
    await session.commit()

    await session.delete(job_run)
    await session.commit()

    stored = await session.get(PublishOutput, publish_output.id)
    assert stored is not None
    assert stored.job_run_id is None


def test_warning_flags_type_matches_portable_json_variant() -> None:
    model_type = ProcessedArticle.__table__.c.warning_flags.type
    migration_type = migration_20260406_0003_processed_article_warning_flags.WARNING_FLAGS_TYPE

    assert str(model_type.compile(dialect=sqlite.dialect())) == "JSON"
    assert str(model_type.compile(dialect=postgresql.dialect())) == "JSONB"
    assert str(migration_type.compile(dialect=sqlite.dialect())) == "JSON"
    assert str(migration_type.compile(dialect=postgresql.dialect())) == "JSONB"
    assert str(model_type.compile(dialect=postgresql.dialect())) == str(migration_type.compile(dialect=postgresql.dialect()))
