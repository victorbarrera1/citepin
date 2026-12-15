import io
import json
import subprocess
import sys

from citepin.mcp import TOOLS, handle, serve


def call(name, **arguments):
    return handle(
        {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": name, "arguments": arguments}}
    )


def test_initialize_echoes_a_known_protocol_version():
    answer = handle(
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}}
    )
    result = answer["result"]
    assert result["protocolVersion"] == "2025-03-26"
    assert result["serverInfo"]["name"] == "citepin"
    assert "tools" in result["capabilities"]
    unknown = handle(
        {"jsonrpc": "2.0", "id": 2, "method": "initialize", "params": {"protocolVersion": "1999"}}
    )
    assert unknown["result"]["protocolVersion"] == "2025-06-18"


def test_notifications_get_no_answer():
    assert handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None


def test_tools_list_has_three_tools_with_schemas():
    answer = handle({"jsonrpc": "2.0", "id": 3, "method": "tools/list"})
    names = [tool["name"] for tool in answer["result"]["tools"]]
    assert names == ["search_pdf", "find_quote", "check_answer"]
    assert all(tool["inputSchema"]["required"] for tool in TOOLS)


def test_search_pdf_returns_pages(lease_pdf):
    result = call("search_pdf", pdf_path=str(lease_pdf), query="terminate notice", k=1)["result"]
    assert result["isError"] is False
    assert result["structuredContent"]["passages"][0]["page"] == 2
    assert result["content"][0]["text"].startswith("[p. 2]")


def test_find_quote_exact_and_approximate(lease_pdf):
    exact = call("find_quote", pdf_path=str(lease_pdf), text="the written consent of the Landlord")["result"]
    assert exact["structuredContent"]["exact"] is True
    assert exact["structuredContent"]["pages"] == [2]
    near = call(
        "find_quote", pdf_path=str(lease_pdf), text="ninety days of written notice to the other party"
    )
    data = near["result"]["structuredContent"]
    assert data["exact"] is False
    assert data["pdf_text"] == "(60) days of written notice to the other party."
    missing = call("find_quote", pdf_path=str(lease_pdf), text="zebra quantum xylophone")["result"]
    assert missing["structuredContent"] == {"found": False}


def test_check_answer_gives_markdown_and_structured_data(lease_pdf):
    answer = '"Either party may terminate this agreement" (p. 2) and "pets are welcome" (p. 2).'
    result = call("check_answer", pdf_path=str(lease_pdf), answer=answer, numbers=False)["result"]
    assert result["structuredContent"]["summary"]["verified"] == 1
    assert result["content"][0]["text"].startswith("### citepin")


def test_tool_errors_are_reported_inside_the_result(tmp_path):
    result = call("check_answer", pdf_path=str(tmp_path / "missing.pdf"), answer="x")["result"]
    assert result["isError"] is True
    assert "PDF not found" in result["content"][0]["text"]
    result = call("check_answer", answer="x")["result"]
    assert result["isError"] is True
    assert "missing argument" in result["content"][0]["text"]


def test_unknown_tool_and_method_are_protocol_errors():
    assert call("delete_everything")["error"]["code"] == -32602
    assert handle({"jsonrpc": "2.0", "id": 9, "method": "resources/list"})["error"]["code"] == -32601


def test_serve_reads_and_writes_one_message_per_line():
    lines = "\n".join(
        [
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"}),
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            "not json",
            "",
        ]
    )
    out = io.StringIO()
    serve(io.StringIO(lines), out)
    answers = [json.loads(line) for line in out.getvalue().splitlines()]
    assert answers[0] == {"jsonrpc": "2.0", "id": 1, "result": {}}
    assert answers[1]["error"]["code"] == -32700


def test_citepin_mcp_command_over_stdio(lease_pdf):
    messages = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {
                "name": "find_quote",
                "arguments": {"pdf_path": str(lease_pdf), "text": "Información en español"},
            },
        },
    ]
    stdin = "".join(json.dumps(m, ensure_ascii=False) + "\n" for m in messages).encode("utf-8")
    result = subprocess.run(
        [sys.executable, "-m", "citepin", "mcp"], input=stdin, capture_output=True, timeout=60
    )
    answers = [json.loads(line) for line in result.stdout.decode("utf-8").splitlines()]
    assert [a["id"] for a in answers] == [1, 2]
    assert answers[1]["result"]["structuredContent"]["pdf_text"] == "Información en español:"
