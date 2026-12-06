# UserscriptMetadataChecker

Check `.user.js` metadata and flag common privilege, DOM injection, and CSP hazards. This is a bounded static scan; it does not execute scripts or fetch `@require` dependencies.

```powershell
py -3 -m ai_tools userscript-metadata-checker .\development\samples\userscript --json
py -3 -m ai_tools userscript-metadata-checker .\development\samples\userscript\offline-label.user.js --text
```

Required header entries: `@name`, `@version`, at least one `@match`, and at least one `@grant` (`none` is valid alone). Repeated `@match` and `@grant` lines are supported. Output is the shared agent report with `status`, `summary`, `issues[]`, and legacy `findings[]`; every issue has `file`, `line`, `rule`, `severity`, `message`, and `fix_hint`.

Exit codes: `0` clean or advisory warnings only; `1` invalid input or IO failure; `2` metadata errors. Broad match/connect grants, remote dependencies, unsafe HTML sinks, dynamic code, and `unsafeWindow` are reported as review guidance, not proof of exploitability.
