# no-hardcoded-data-paths (ESLint `lintel/no-hardcoded-data-paths`, ast-grep `no-hardcoded-data-paths`)

**Why.** An evaluation script read `Path("/home/alice/projects/app/data/catalog.json")`. It ran on one machine
only, and moving the data to another drive became a code change.

**Flags.** String literals starting with `/home/<user>/`, `/root/`, `/mnt/<x>`, `/Users/<user>/`, `/Volumes/<name>/`,
`~/`, or a Windows drive with a path after it (`D:/data`), including template literals and f-strings. Docstrings and
JS module specifiers are ignored. Files named `settings.py` are exempt. The rule does not decide which drive is right.

**Instead.** Declare roots once, as validated settings, and join onto them:

```python
class Settings(BaseSettings):
    data_root: Path
    output_root: Path
CATALOG = settings.data_root / "catalog.json"
```

Settings that live in another file: give that file a file-level `ast-grep-ignore: no-hardcoded-data-paths` with a
`reason=`. ESLint option: `settingsFiles`.

**Known limits.**

- A web route with two or more segments, such as `/home/dashboard/settings`, looks the same as a home directory and is
  flagged. Rename the route, or suppress it with a reason.
- A bare home directory with nothing after it (`/home/alice`) is not flagged, because `/home/dashboard` is a web route.
- `/media/<user>/`, where Linux mounts removable drives, is not flagged: `/media/uploads/cat.png` is a common web path.
- A drive root alone (`C:/`) is not flagged. A lower-case drive needs a folder and a slash after it (`d:/data/x`),
  because `a:/b` and the regular expression `x:\d+` start the same way, so `d:/data` is missed.
- Only the start of the string is read, so `file:///home/alice/data` is not flagged.
