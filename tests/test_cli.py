import io
import json
import subprocess
import sys

import pytest

from citepin import cli

GOOD = '"No pets are allowed without the written consent of the Landlord" (p. 2)\n'
BAD = GOOD + '"The Landlord may enter the unit at any time without notice" (p. 2)\n'


def write(tmp_path, text, name="answer.md"):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return str(path)


def test_exit_0_when_everything_is_verified(lease_pdf, tmp_path, capsys):
    code = cli.main(["check", str(lease_pdf), write(tmp_path, GOOD), "--color", "never"])
    out = capsys.readouterr().out
    assert code == 0
    assert "✓ verified" in out


def test_exit_1_when_a_quote_is_not_found(lease_pdf, tmp_path, capsys):
    assert cli.main(["check", str(lease_pdf), write(tmp_path, BAD)]) == 1
    assert "✗ not found" in capsys.readouterr().out


def test_fail_on_none_and_custom_lists(lease_pdf, tmp_path):
    answer = write(tmp_path, BAD)
    assert cli.main(["check", str(lease_pdf), answer, "--fail-on", "none"]) == 0
    wrong_page = write(tmp_path, '"Either party may terminate this agreement" (p. 1)', "w.md")
    assert cli.main(["check", str(lease_pdf), wrong_page]) == 0
    assert cli.main(["check", str(lease_pdf), wrong_page, "--fail-on", "not-found,wrong-page"]) == 1


def test_unknown_fail_on_verdict_is_a_usage_error(lease_pdf, tmp_path, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["check", str(lease_pdf), write(tmp_path, GOOD), "--fail-on", "maybe"])
    assert exc.value.code == 2
    assert "unknown verdict maybe" in capsys.readouterr().err


def test_json_and_markdown_formats(lease_pdf, tmp_path, capsys):
    answer = write(tmp_path, BAD)
    cli.main(["check", str(lease_pdf), answer, "--format", "json"])
    data = json.loads(capsys.readouterr().out)
    assert data["summary"]["not_found"] == 1
    cli.main(["check", str(lease_pdf), answer, "--format", "markdown"])
    assert capsys.readouterr().out.startswith("### citepin")


def test_highlight_writes_a_copy_next_to_the_pdf(lease_pdf, tmp_path, capsys):
    cli.main(["check", str(lease_pdf), write(tmp_path, GOOD), "--highlight"])
    assert (tmp_path / "lease.citepin.pdf").is_file()
    assert "highlighted copy:" in capsys.readouterr().err
    target = tmp_path / "sub dir" / "out.pdf"
    target.parent.mkdir()
    cli.main(["check", str(lease_pdf), write(tmp_path, GOOD), "--highlight", str(target)])
    assert target.is_file()


def test_answer_from_stdin(lease_pdf, monkeypatch, capsys):
    fake = io.TextIOWrapper(io.BytesIO(GOOD.encode("utf-8")), encoding="utf-8")
    monkeypatch.setattr(sys, "stdin", fake)
    assert cli.main(["check", str(lease_pdf)]) == 0


def test_answer_with_bom_and_windows_newlines(lease_pdf, tmp_path):
    path = tmp_path / "bom.md"
    path.write_bytes("﻿".encode() + GOOD.replace("\n", "\r\n").encode("utf-8"))
    assert cli.main(["check", str(lease_pdf), str(path)]) == 0


def test_missing_files_and_scanned_pdfs_exit_2(lease_pdf, tmp_path, pdf_factory, capsys):
    assert cli.main(["check", str(tmp_path / "nope.pdf"), write(tmp_path, GOOD)]) == 2
    assert "PDF not found" in capsys.readouterr().err
    assert cli.main(["check", str(lease_pdf), str(tmp_path / "nope.md")]) == 2
    empty = pdf_factory([[]], "scan.pdf")
    assert cli.main(["check", str(empty), write(tmp_path, GOOD)]) == 2
    assert "no text layer" in capsys.readouterr().err
    broken = tmp_path / "broken.pdf"
    broken.write_bytes(b"not a pdf at all")
    assert cli.main(["check", str(broken), write(tmp_path, GOOD)]) == 2


def test_utf8_output_survives_a_cp1252_console(lease_pdf, tmp_path):
    env_code = (
        "import sys, io;"
        "sys.stdout = io.TextIOWrapper(io.BytesIO(), encoding='cp1252');"
        "from citepin import cli;"
        f"code = cli.main(['check', {str(lease_pdf)!r}, {write(tmp_path, GOOD)!r}]);"
        "sys.stdout.flush(); out = sys.stdout.buffer.getvalue().decode('utf-8');"
        "assert '✓' in out, out; print(code, file=sys.stderr)"
    )
    result = subprocess.run([sys.executable, "-c", env_code], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert result.stderr.strip().endswith("0")


def test_module_entry_point(lease_pdf, tmp_path):
    result = subprocess.run(
        [sys.executable, "-m", "citepin", "check", str(lease_pdf), write(tmp_path, GOOD)],
        capture_output=True,
    )
    assert result.returncode == 0
    assert "verified" in result.stdout.decode("utf-8")
