"""Diff engine skips known-binary formats and oversized files."""

from pathlib import Path

import pygit2

from gitmgr.core.diff_engine import DiffEngine, has_binary_extension


def _commit(repo_path, files: dict[str, bytes], message="change") -> str:
    repo = pygit2.Repository(repo_path)
    for name, data in files.items():
        Path(repo_path, name).write_bytes(data)
        repo.index.add(name)
    repo.index.write()
    sig = pygit2.Signature("T", "t@example.com")
    oid = repo.create_commit("HEAD", sig, sig, message, repo.index.write_tree(),
                             [repo.head.target])
    return str(oid)


def _by_path(diffs):
    return {d.new_path: d for d in diffs}


def test_text_only_pdf_is_binary_without_lines(temp_repo):
    # Starts with ASCII and has no NUL byte, so libgit2 alone calls it text.
    pdf = b"%PDF-1.7\n" + b"".join(b"obj %d stream\n" % i for i in range(5000))
    oid = _commit(temp_repo, {"book.pdf": pdf, "notes.md": b"hello\n"})
    files = _by_path(DiffEngine(pygit2.Repository(temp_repo)).diff_commit(oid))
    assert files["book.pdf"].is_binary and files["book.pdf"].hunks == []
    assert not files["notes.md"].is_binary and files["notes.md"].additions == 1


def test_oversized_text_file_is_listed_but_not_diffed(temp_repo):
    big = b"x = 1\n" * 50_000  # 300 KB
    oid = _commit(temp_repo, {"big.py": big, "small.py": b"y = 2\n"})
    engine = DiffEngine(pygit2.Repository(temp_repo), max_file_bytes=100_000)
    files = _by_path(engine.diff_commit(oid))
    assert files["big.py"].is_too_large and files["big.py"].hunks == []
    assert files["big.py"].size == len(big)
    assert not files["small.py"].is_too_large and files["small.py"].hunks


def test_limit_can_be_disabled(temp_repo):
    big = b"x = 1\n" * 50_000
    oid = _commit(temp_repo, {"big.py": big})
    engine = DiffEngine(pygit2.Repository(temp_repo), max_file_bytes=None)
    (diff,) = engine.diff_commit(oid)
    assert not diff.is_too_large and diff.additions == 50_000


def test_unstaged_oversized_file_is_measured_from_disk(temp_repo):
    _commit(temp_repo, {"big.txt": b"a\n"})
    Path(temp_repo, "big.txt").write_bytes(b"b\n" * 100_000)
    engine = DiffEngine(pygit2.Repository(temp_repo), max_file_bytes=10_000)
    (diff,) = engine.diff_workdir()
    assert diff.is_too_large and diff.size == 200_000


def test_has_binary_extension():
    assert has_binary_extension("docs/EE-Book.PDF")
    assert has_binary_extension("a/b.epub")
    assert not has_binary_extension("icon.svg")
    assert not has_binary_extension("Makefile")
    assert not has_binary_extension(None)
