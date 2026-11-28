"""Test harness for nomadNews — standard library only.

Every test run works on a throwaway copy of the repository in a temp
directory, with storage_path/files_path rewritten to point inside that
copy, so tests never touch a real node's database or files and need no
edits to main.py's configuration block.
"""
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IGNORE = shutil.ignore_patterns(".git", "tests", "__pycache__", "*.pyc")


def make_sandbox():
    """Copy the repo to a temp dir and repoint storage/files paths into it.
    Returns the sandbox directory."""
    root = tempfile.mkdtemp(prefix="nomadnews_test_")
    app = os.path.join(root, "app")
    shutil.copytree(REPO_ROOT, app, ignore=IGNORE)
    storage = os.path.join(root, "storage")
    files = os.path.join(root, "files")
    main_py = os.path.join(app, "main.py")
    with open(main_py, encoding="utf-8") as f:
        src = f.read()
    src, n1 = re.subn(r'^storage_path\s*=.*$', f'storage_path = {storage!r}', src, count=1, flags=re.M)
    src, n2 = re.subn(r'^files_path\s*=.*$', f'files_path   = {files!r}', src, count=1, flags=re.M)
    assert n1 == 1 and n2 == 1, "could not rewrite storage_path/files_path in main.py"
    with open(main_py, "w", encoding="utf-8") as f:
        f.write(src)
    return app


def load_main(app_dir, module_name=None):
    """Import the sandbox's main.py as a fresh module object."""
    module_name = module_name or f"nn_main_{abs(hash(app_dir))}"
    if app_dir not in sys.path:
        sys.path.insert(0, app_dir)
    spec = importlib.util.spec_from_file_location(module_name, os.path.join(app_dir, "main.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    # Pages and lxmf_bot.py do `import main as m`; make that resolve to
    # this same module instance for in-process imports.
    sys.modules["main"] = mod
    return mod


def run_page(app_dir, relpath, env=None, timeout=60):
    """Execute one .mu page the way NomadNet does (fresh process, request
    data in environment variables). Returns (returncode, stdout, stderr)."""
    full_env = {k: v for k, v in os.environ.items() if not k.startswith(("var_", "field_"))}
    full_env.pop("remote_identity", None)
    full_env.update(env or {})
    p = subprocess.run(
        [sys.executable, os.path.join(app_dir, relpath)],
        cwd=app_dir, env=full_env, capture_output=True, text=True, timeout=timeout,
    )
    return p.returncode, p.stdout, p.stderr


def cleanup_sandbox(app_dir):
    shutil.rmtree(os.path.dirname(app_dir), ignore_errors=True)
