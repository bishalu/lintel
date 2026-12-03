# no-hardcoded-data-paths (ESLint `lintel/no-hardcoded-data-paths`, ast-grep `no-hardcoded-data-paths`)

**Why.** An evaluation script read `Path("/home/alice/projects/app/data/catalog.json")`. It ran on one machine
only, and moving the data to another drive became a code change.

**Flags.** String literals starting with `/home/<user>`, `/root/`, `/mnt/<x>`, `/Users/<user>`, `~/`, or a Windows
drive, including f-strings. Docstrings are ignored. Files named `settings.py` are exempt. The rule does not decide
which drive is right.

**Instead.** Declare roots once, as validated settings, and join onto them:

```python
class Settings(BaseSettings):
    data_root: Path
    output_root: Path
CATALOG = settings.data_root / "catalog.json"
```

Settings that live in another file: give that file a file-level `ast-grep-ignore: no-hardcoded-data-paths` with a
`reason=`. ESLint option: `settingsFiles`.
