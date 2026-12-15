import json

import pytest

from citepin import cli, pdftext
from citepin.ask import NOT_IN_DOCUMENT, ask, prompt, repair_request
from citepin.llm import LLMError, client, settings
from citepin.retrieve import passages, search
from citepin.verify import CLOSE, NOT_FOUND, VERIFIED, check

from .fake_llm import FakeLLM

GOOD = 'You need "sixty (60) days of written notice to the other party" (p. 2).'
BAD = 'You need "ninety days of written notice to the other party" (p. 2).'


@pytest.fixture
def fake():
    servers = []

    def start(replies):
        server = FakeLLM(replies)
        servers.append(server)
        return server

    yield start
    for server in servers:
        server.close()


def test_passages_and_search_find_the_right_page(lease_pdf):
    doc = pdftext.load(lease_pdf)
    assert {p.page for p in passages(doc)} == {1, 2, 3}
    best = search(doc, "How much notice to terminate the agreement?", k=2)
    assert best[0].page == 2
    assert search(doc, "zebra", k=2) == []


def test_prompt_labels_passages_with_pages(lease_pdf):
    doc = pdftext.load(lease_pdf)
    messages = prompt("notice?", search(doc, "notice terminate"))
    assert messages[0]["role"] == "system"
    assert "[p. 2]" in messages[1]["content"]
    assert "Question: notice?" in messages[1]["content"]


def test_a_good_first_answer_is_not_repaired(lease_pdf):
    doc = pdftext.load(lease_pdf)
    calls = []

    def complete(messages):
        calls.append(messages)
        return GOOD

    answer = ask(doc, "How much notice?", complete)
    assert len(calls) == 1
    assert answer.rounds == 1
    assert [r.verdict for r in answer.report.results] == [VERIFIED]


def test_a_bad_quote_is_sent_back_with_the_real_text(lease_pdf):
    doc = pdftext.load(lease_pdf)
    replies = iter([BAD, GOOD])
    calls = []

    def complete(messages):
        calls.append(messages)
        return next(replies)

    answer = ask(doc, "How much notice?", complete)
    assert answer.rounds == 2
    assert answer.text == GOOD
    assert answer.history == [BAD, GOOD]
    repair = calls[1][-1]["content"]
    assert '"ninety days of written notice to the other party" is not word for word' in repair
    assert 'Closest text in the PDF (p. 2): "(60) days of written notice to the other party."' in repair


def test_repairs_stop_at_the_limit(lease_pdf):
    doc = pdftext.load(lease_pdf)
    answer = ask(doc, "How much notice?", lambda messages: BAD, repairs=2)
    assert answer.rounds == 3
    assert answer.report.results[0].verdict in (CLOSE, NOT_FOUND)
    assert ask(doc, "How much notice?", lambda messages: BAD, repairs=0).rounds == 1


def test_refusal_is_reported_and_not_repaired(lease_pdf):
    doc = pdftext.load(lease_pdf)
    answer = ask(doc, "What is the parking fee?", lambda messages: NOT_IN_DOCUMENT)
    assert answer.refused
    assert answer.rounds == 1
    assert answer.to_dict()["refused"] is True


def test_repair_request_is_none_when_everything_passed(lease_pdf):
    doc = pdftext.load(lease_pdf)
    assert repair_request(doc, check(doc, GOOD)) is None


def test_client_talks_to_an_openai_compatible_server(fake, monkeypatch):
    monkeypatch.setenv("CITEPIN_API_KEY", "sk-test")
    server = fake(["hello"])
    complete = client("tiny-model", server.url)
    assert complete([{"role": "user", "content": "hi"}]) == "hello"
    request = server.requests[0]
    assert request["model"] == "tiny-model"
    assert request["temperature"] == 0
    assert request["_auth"] == "Bearer sk-test"
    assert request["_path"] == "/v1/chat/completions"


def test_client_error_explains_how_to_start_ollama():
    complete = client("m", "http://127.0.0.1:9", timeout=2)
    with pytest.raises(LLMError, match="ollama serve"):
        complete([{"role": "user", "content": "hi"}])


def test_settings_come_from_the_environment(monkeypatch):
    monkeypatch.setenv("CITEPIN_MODEL", "qwen3:4b")
    monkeypatch.setenv("CITEPIN_BASE_URL", "http://example.test/v1/")
    monkeypatch.delenv("CITEPIN_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert settings() == ("qwen3:4b", "http://example.test/v1", None)
    assert settings("other")[0] == "other"


def test_cli_ask_prints_the_checked_answer(lease_pdf, fake, capsys):
    server = fake([BAD, GOOD])
    code = cli.main(["ask", str(lease_pdf), "How much notice?", "--base-url", server.url, "--model", "m"])
    out = capsys.readouterr().out
    assert code == 0
    assert out.startswith(GOOD)
    assert "rewritten 1 time(s)" in out
    assert "✓ verified" in out


def test_cli_ask_json_and_exit_code(lease_pdf, fake, capsys):
    server = fake([BAD, BAD])
    code = cli.main(["ask", str(lease_pdf), "notice?", "--base-url", server.url, "--format", "json"])
    data = json.loads(capsys.readouterr().out)
    assert code == 1
    assert data["rounds"] == 2
    assert data["summary"]["close"] == 1
    assert data["passages"][0]["page"] == 2


def test_cli_ask_without_a_server_exits_2(lease_pdf, capsys):
    args = ["ask", str(lease_pdf), "notice?", "--base-url", "http://127.0.0.1:9/v1", "--timeout", "2"]
    code = cli.main(args)
    assert code == 2
    assert "could not reach" in capsys.readouterr().err
