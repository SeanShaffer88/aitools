# Check a CtxDrop MCP bundle

Use `tools/testing/test-ctxdrop-mcp-bundle.py` on Windows 11 x64 with Python 3.11 or later. Use only a bundle you trust to execute. Pass the exact SHA-256 of that bundle and the SHA-256 of the expected application executable read from the matching installer. Use lowercase hex.

Example with local build files and a scratch folder:

```powershell
$bundle = "candidate\CtxDrop-1.1.0-mcp.mcpb"
$bundleSha = (Get-FileHash -LiteralPath $bundle).Hash.ToLowerInvariant()
$exeSha = (Get-FileHash -LiteralPath "candidate\verified-installer-payload\CtxDrop.exe").Hash.ToLowerInvariant()
python tools/testing/test-ctxdrop-mcp-bundle.py $bundle $bundleSha $exeSha "test-scratch" --version 1.1.0 --dry-run
python tools/testing/test-ctxdrop-mcp-bundle.py $bundle $bundleSha $exeSha "test-scratch" --version 1.1.0
```

For a release, source the expected bundle hash from the verified stage receipt, not solely from the downloaded file. Dry run computes both hashes, checks the MCP bundle manifest, writes no files, and starts no program.

The live check creates one unique scratch subdirectory with portable settings and synthetic inputs. It sends a mixed TXT and Markdown selection over MCP, checks the three available native DOCX, RTF, and Markdown routes, and verifies Unicode, tabs, literal Markdown, collision handling, and unchanged source bytes. The fixture files and stderr remain in the scratch directory for review. No account, private file, external converter, or network service is needed. The executable is trusted code, not sandboxed by the harness.

This smoke test does not prove Office pagination, Windows installer behavior, background module functionality, or future MCP protocol compatibility. It cannot waive a release gate.
