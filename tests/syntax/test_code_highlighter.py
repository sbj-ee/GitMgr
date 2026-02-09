"""Tests for syntax code highlighter."""

from gitmgr.syntax.code_highlighter import syntax_highlight_line


class TestSyntaxHighlightLine:
    """Tests for the syntax_highlight_line function."""

    def test_python_returns_html(self):
        """Python code should produce HTML with span tags."""
        result = syntax_highlight_line("def foo():", "test.py")
        assert result is not None
        assert "<span" in result

    def test_unknown_extension_returns_none(self):
        """Unknown file extensions should return None."""
        result = syntax_highlight_line("hello world", "file.xyzabc123")
        assert result is None

    def test_empty_content_returns_none(self):
        """Empty or whitespace-only content should return None."""
        result = syntax_highlight_line("", "test.py")
        assert result is None
        result = syntax_highlight_line("   ", "test.py")
        assert result is None

    def test_dark_mode_differs(self):
        """Dark and light mode should produce different output."""
        light = syntax_highlight_line("def foo():", "test.py", dark_mode=False)
        dark = syntax_highlight_line("def foo():", "test.py", dark_mode=True)
        assert light is not None
        assert dark is not None
        # The styles should differ (different color schemes)
        assert light != dark

    def test_javascript_returns_html(self):
        """JavaScript code should be highlighted."""
        result = syntax_highlight_line(
            "function foo() { return 42; }", "app.js"
        )
        assert result is not None
        assert "<span" in result
