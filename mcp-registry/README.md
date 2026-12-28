# Optional local MCP Registry listings

These are source-only discovery records, not new application releases or remotely hosted services. Both MCP implementations report version `0.1.0`.

| Listing | Immutable source | Local scope |
| --- | --- | --- |
| `io.github.SeanShaffer88/toolbox-discovery` | [aitools v2.7.0 setup](https://github.com/SeanShaffer88/aitools/blob/18b3d24ae5cff0c48f95cf28250123e3a6ae8824/docs/TOOLBOX-MCP-PILOT.md) | Two read-only catalog tools. No Toolbox command execution or project data access. |
| `io.github.SeanShaffer88/filetype-test-pack` | [FileTypeTestPack setup](https://github.com/SeanShaffer88/aitools/blob/c033721e2358b339d480b70b0c49cffbf92e6c2a/docs/FILETYPE-TEST-PACK-MCP.md) | Five tools for fixed synthetic fixture recipes, approval-bound creation and byte verification in dedicated local scratch. Not independent file-format validation via MCP. |

Use the pinned setup docs with a trusted local stdio client and reviewed Python executable. Neither entry offers automatic installation, a remote endpoint, credentials, source uploads or arbitrary command execution. Listing does not guarantee compatibility with a particular host or make a downloadable package available.

## Maintainer publication

The [manual workflow](../.github/workflows/publish-reviewed-mcp.yml) requires the exact owner and triggering owner, the `main` branch, a server choice and the literal confirmation `publish-reviewed-source-listing-0.1.0`. Ordinary CI, pushes, tags, releases and pull requests cannot trigger publication. It accepts only the two fixed manifests and binds each to the public source commit, source/document Git blob IDs and exact LF metadata SHA-256. Use reviewed main-branch code only; no repository setting changes are required by this workflow.

The hosted job pins the publisher and checks both archive and Sigstore bundle SHA-256 and the release workflow's signing identity before extraction. It uses GitHub OIDC against the official production registry, not a PAT. There is no package upload, service deployment or release action. Recheck publisher security advisories, pins and maintainer authorization before any dispatch. The pinned `v1.8.47` is above the affected versions described in [the registry authentication advisory](https://github.com/modelcontextprotocol/registry/security/advisories/GHSA-gffq-g4jm-4rph).

Only an absent public record (HTTP 404 for latest and the specific version, including the lowercase name alias) allows a first publish. Existing or indeterminate records stop the job. A successful publish command alone is not sufficient: the workflow checks exact public name, version, description, title, repository, immutable setup URL, active/latest metadata and absence of remote/package entries. Readback delay may require manual investigation; never retry the publication blindly. The registry and downstream clients may be delayed. No automatic registry status update, deletion or version bump is performed.

References: [registry custom-install policy](https://github.com/modelcontextprotocol/registry/blob/main/docs/reference/server-json/official-registry-requirements.md), [server schema](https://static.modelcontextprotocol.io/schemas/2025-12-11/server.schema.json), [manual OIDC workflow guidance](https://modelcontextprotocol.io/registry/github-actions), [publisher release v1.8.47](https://github.com/modelcontextprotocol/registry/releases/tag/v1.8.47). Verify the current registry documentation before later changes.
