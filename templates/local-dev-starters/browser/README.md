# Local browser test starter

From this folder on Windows 11 with Python 3.14 and uv:

```powershell
uv venv --no-config --python 3.14 --no-python-downloads .venv
uv pip sync requirements-win.lock --no-config --require-hashes --python .\.venv\Scripts\python.exe
$env:PLAYWRIGHT_BROWSERS_PATH = Join-Path $PWD '.browsers'
.\.venv\Scripts\python.exe -I -m playwright install --only-shell chromium
.\Test-Browser.ps1
```

The first setup needs network access. The tests after that use a synthetic page served on Windows loopback and do not need a public website. The checks cover adding a list item, reload, and rejection of empty input. They do not test production data, other browsers, accessibility tools, or firewall protection. A separate browser context starts for each test. Do not point this example at a signed-in site.

[Playwright installation guide](https://playwright.dev/python/docs/intro)
