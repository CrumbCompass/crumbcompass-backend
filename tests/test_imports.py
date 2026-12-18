"""No circular imports between app.core.security and app.api.deps (STATUS B-4)."""
import subprocess  # noqa: S404 - runs this interpreter on fixed module names
import sys

import pytest


@pytest.mark.parametrize("module", ["app.core.security", "app.api.deps", "app.main"])
def test_module_imports_on_its_own(module, tmp_path):
    """Each module imports first in a fresh interpreter, whatever the import order."""
    result = subprocess.run(  # noqa: S603 - fixed args, no shell
        [sys.executable, "-c", f"import {module}"],
        capture_output=True,
        text=True,
        env={"DATABASE_URL": f"sqlite:///{tmp_path}/imports.db", "PATH": ""},
    )
    assert result.returncode == 0, result.stderr
