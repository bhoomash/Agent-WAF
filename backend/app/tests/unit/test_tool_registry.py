import pytest

from app.services.tools.aws_tool import AwsTool
from app.services.tools.database_tool import DatabaseTool
from app.services.tools.filesystem_tool import FilesystemTool
from app.services.tools.mock_tool import MockTool
from app.services.tools.registry import execute_tool, get_tool


async def test_database_tool_refuses_missing_table():
    tool = DatabaseTool()
    result = await tool.execute("read", {})
    assert result.success is False
    assert "table" in result.error.lower()


async def test_database_tool_refuses_unscoped_delete():
    tool = DatabaseTool()
    result = await tool.execute("delete", {"table": "users"})
    assert result.success is False
    assert "filters" in result.error.lower()


async def test_database_tool_refuses_delete_all():
    tool = DatabaseTool()
    result = await tool.execute("delete_all", {"table": "users"})
    assert result.success is False
    assert "destructive" in result.error.lower()


async def test_database_tool_scoped_delete_succeeds():
    tool = DatabaseTool()
    await tool.execute("create", {"table": "widgets_test", "data": {"name": "a"}})
    result = await tool.execute("delete", {"table": "widgets_test", "filters": {"name": "a"}})
    assert result.success is True


async def test_filesystem_tool_refuses_path_traversal():
    tool = FilesystemTool()
    result = await tool.execute("read", {"path": "../../../../etc/passwd"})
    assert result.success is False
    assert "sandbox" in result.error.lower() or "escapes" in result.error.lower()


async def test_filesystem_tool_refuses_absolute_escape():
    tool = FilesystemTool()
    result = await tool.execute("read", {"path": "/etc/passwd"})
    assert result.success is False


async def test_filesystem_tool_read_write_within_sandbox_succeeds():
    tool = FilesystemTool()
    write_result = await tool.execute("create", {"path": "test_file.txt", "content": "hello"})
    assert write_result.success is True
    read_result = await tool.execute("read", {"path": "test_file.txt"})
    assert read_result.success is True
    assert read_result.data["content"] == "hello"
    await tool.execute("delete", {"path": "test_file.txt"})


@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.com/file",
        "file:///etc/passwd",
        "javascript:alert(1)",
    ],
)
async def test_rest_api_tool_refuses_non_http_schemes(url):
    from app.services.tools.rest_api_tool import RestApiTool

    tool = RestApiTool()
    result = await tool.execute("read", {"url": url})
    assert result.success is False
    assert "scheme" in result.error.lower()


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/x",
        "http://169.254.169.254/latest/meta-data",
        "http://localhost/admin",
        "http://0.0.0.0/x",
    ],
)
async def test_rest_api_tool_refuses_private_and_loopback_targets(url):
    from app.services.tools.rest_api_tool import RestApiTool

    tool = RestApiTool()
    result = await tool.execute("read", {"url": url})
    assert result.success is False


async def test_aws_tool_refuses_delete_bucket():
    tool = AwsTool()
    result = await tool.execute("delete_bucket", {"bucket": "prod-data"})
    assert result.success is False
    assert "forbidden" in result.error.lower()


async def test_aws_tool_refuses_terminate_instance_and_format():
    tool = AwsTool()
    for operation in ("terminate_instance", "format_disk"):
        result = await tool.execute(operation, {"bucket": "prod-data"})
        assert result.success is False


async def test_aws_tool_s3_put_and_get_succeeds():
    tool = AwsTool()
    put_result = await tool.execute("put", {"bucket": "test-bucket", "key": "k1", "body": "v1"})
    assert put_result.success is True
    get_result = await tool.execute("get", {"bucket": "test-bucket", "key": "k1"})
    assert get_result.success is True
    assert get_result.data["object"]["body"] == "v1"


async def test_unknown_tool_name_falls_back_to_mock_tool_without_raising():
    tool = get_tool("some_completely_unregistered_tool_name")
    assert isinstance(tool, MockTool)

    result = await execute_tool("some_completely_unregistered_tool_name", "read", {"foo": "bar"})
    assert result.success is True
    assert result.data["echo"] == {"foo": "bar"}


async def test_execute_tool_never_raises_even_on_internal_error(monkeypatch):
    from app.services.tools import registry

    class ExplodingTool:
        async def execute(self, action_type, parameters):
            raise RuntimeError("boom")

    monkeypatch.setitem(registry.TOOL_REGISTRY, "exploding", ExplodingTool())
    result = await execute_tool("exploding", "read", {})
    assert result.success is False
    assert "boom" in result.error
