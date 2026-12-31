# Recipe: test what the deploy bundle contains

This is a test to copy into a repo. lintel does not ship a rule for it.

**Why.** An unanchored directory pattern in `.gcloudignore` (e.g. `data/`) also matches `src/pkg/data/`, so real
source code silently left the deploy bundle. The service deployed and then failed at import time.

**Instead.** A test asks the deploy tool itself which files it would upload, and asserts the source tree is all there:

```python
# tests/test_deploy_bundle.py
def test_gcloud_bundle_contains_all_source():
    listed = set(subprocess.run(["gcloud", "meta", "list-files-for-upload", "."], capture_output=True,
                                text=True, check=True).stdout.split())
    source = {p.as_posix() for p in Path("src").rglob("*.py")}
    assert source <= listed, f"excluded by .gcloudignore: {sorted(source - listed)[:10]}"
```

For Docker contexts, do the same with a throwaway build stage that runs `find /ctx -type f` and compare. Also
anchor ignore patterns (`/data/`, not `data/`).
