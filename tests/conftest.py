import os

import pytest


@pytest.fixture(scope="module", params=["chromium", "firefox"])
def browser(request):
    """Skipped where a browser is missing, except on the build server, where a skipped test would pass for a finished one."""
    playwright = pytest.importorskip("playwright.sync_api")
    with playwright.sync_playwright() as p:
        try:
            instance = getattr(p, request.param).launch()
        except playwright.Error as problem:
            if "CI" in os.environ:
                raise
            pytest.skip(str(problem).splitlines()[0])
        yield instance
        instance.close()
