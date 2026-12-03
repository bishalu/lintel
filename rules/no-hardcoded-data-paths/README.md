# no-hardcoded-data-paths (ESLint `lintel/no-hardcoded-data-paths`, Python `LNT004`)

**Why.** `/home/<user>/projects/...` and `/mnt/d/...` literals tie code to one machine's disk layout
(104 found). They also make moving data between drives (C: for hot training data, D:/E: for outputs and
archives) a code change.

**Flags.** String literals starting with `/home/<user>`, `/root/`, `/mnt/<x>`, `/Users/<user>`, `~/`, or a Windows
drive. Docstrings are ignored. The rule does **not** decide which drive is right: hot training data on C: is fine.

**Instead.** Declare roots once, as validated settings, and join onto them:

```python
class Settings(BaseSettings):
    data_root: Path              # e.g. C:-backed for a live training run, D: for archives
    output_root: Path
CATALOG = settings.data_root / "catalog_manifest_v1.json"
```

Option: `settingsFiles` / `settings-files` exempts the settings module, where defaults may live.
