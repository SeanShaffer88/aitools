# Source-only candidate verification

Status: synthetic Windows checks PASS; publication is not performed.
This source incorporates reviewed fixes for literal Markdown whitespace,
math and strikethrough delimiters, locator interpretation, and the nullable
required evidence digest. The repository fixture uses canonical LF line
endings; receipt pins are from this exact normalized fixture, not earlier
synthetic examples with different line endings.

Test host: Windows, Python 3.15.3. Standard-library-only commands:

    python -I -B tests/test_report_export.py
    python -I -B -O tests/test_report_export.py

Both suites exited zero; each ran ten cases, nine passed, one non-Windows-only
refusal case skipped on Windows. Normal elapsed 0.030s; optimized elapsed 0.029s. No failures.
Linux/macOS execution and actual private report output remain unqualified.
File export fails closed outside admitted Windows fixed local volumes.
Markdown source escaping is tested, not every renderer extension or visual
layout. No accessibility, evidence authentication, or hostile same-user
race/ACL boundary certification.

Actual fictional source CLI example passed under Python -O. The exact current
synthetic fixture SHA256 is
66cc2c034c5504d6e96e700c883222ae8d06c0da1018df0ce04a273ea4927e93.
The source-only receipt SHA256 is
049520f9cf6039ea455f15afd016fa0372df106252b9cca4b89c7454673064b5.
Output hashes for this fixture:
- report.md 1295 bytes SHA256 5ffd5fc31415fb2b03490280438afb9b8e530389bc864554c2be9e7c119f3187
- report.tex 1309 bytes SHA256 11146974c9dc76059a571fa4e10e89a032b32d4e0175b8e563f9b3e34a75de24
- bindings.json 829 bytes SHA256 e911c1a24508adc9c5649093d2571f00a1d8dd63689b08178fb8ecaa3c8b26c3

Generated output is not committed. No URL fetch, compiler, bundle, signature
receipt, machine-specific configuration, actual project source, published
asset or PDF data included. MIT applies to newly authored source files only.
No actual evidence, project readiness or publication authority established.
