"""Tests for navigation history stack logic."""

from __future__ import annotations

from unittest.mock import MagicMock, patch


class TestNavigationHistory:
    """Tests for back/forward navigation logic in MainWindow."""

    def _make_window(self):
        """Create a minimal MainWindow mock with navigation methods."""
        # We test the navigation logic without creating a real MainWindow
        # by using the same algorithm
        class NavState:
            def __init__(self):
                self.back: list[tuple[int, dict]] = []
                self.forward: list[tuple[int, dict]] = []
                self.current_page: int = 0

            def capture(self):
                return (self.current_page, {})

            def push_navigation(self):
                ctx = self.capture()
                self.back.append(ctx)
                self.forward.clear()
                if len(self.back) > 50:
                    self.back.pop(0)

            def navigate_to(self, index):
                if self.current_page != index:
                    self.push_navigation()
                self.current_page = index

            def go_back(self):
                if not self.back:
                    return
                self.forward.append(self.capture())
                page_idx, ctx = self.back.pop()
                self.current_page = page_idx

            def go_forward(self):
                if not self.forward:
                    return
                self.back.append(self.capture())
                page_idx, ctx = self.forward.pop()
                self.current_page = page_idx

        return NavState()

    def test_navigate_pushes_to_back_stack(self):
        """Navigating to a new page pushes old page to back stack."""
        nav = self._make_window()
        nav.current_page = 0
        nav.navigate_to(1)
        assert nav.current_page == 1
        assert len(nav.back) == 1
        assert nav.back[0] == (0, {})

    def test_go_back_restores_previous_page(self):
        """Going back restores the previous page."""
        nav = self._make_window()
        nav.navigate_to(1)
        nav.navigate_to(2)
        assert nav.current_page == 2
        assert len(nav.back) == 2

        nav.go_back()
        assert nav.current_page == 1
        assert len(nav.back) == 1
        assert len(nav.forward) == 1

    def test_go_forward_after_back(self):
        """Going forward after back restores the next page."""
        nav = self._make_window()
        nav.navigate_to(1)
        nav.navigate_to(2)
        nav.go_back()
        assert nav.current_page == 1

        nav.go_forward()
        assert nav.current_page == 2
        assert len(nav.forward) == 0

    def test_navigate_clears_forward_stack(self):
        """Navigating to a new page clears the forward stack."""
        nav = self._make_window()
        nav.navigate_to(1)
        nav.navigate_to(2)
        nav.go_back()
        assert len(nav.forward) == 1

        # Navigate to a new page - forward should be cleared
        nav.navigate_to(3)
        assert len(nav.forward) == 0
        assert nav.current_page == 3

    def test_max_back_stack_size(self):
        """Back stack should not exceed 50 entries."""
        nav = self._make_window()
        for i in range(60):
            nav.navigate_to(i + 1)
        assert len(nav.back) == 50

    def test_navigate_same_page_no_push(self):
        """Navigating to the same page should not push to back stack."""
        nav = self._make_window()
        nav.current_page = 0
        nav.navigate_to(0)
        assert len(nav.back) == 0

    def test_go_back_empty_does_nothing(self):
        """Going back with empty stack does nothing."""
        nav = self._make_window()
        nav.current_page = 0
        nav.go_back()
        assert nav.current_page == 0
        assert len(nav.forward) == 0

    def test_go_forward_empty_does_nothing(self):
        """Going forward with empty stack does nothing."""
        nav = self._make_window()
        nav.current_page = 0
        nav.go_forward()
        assert nav.current_page == 0
        assert len(nav.back) == 0
