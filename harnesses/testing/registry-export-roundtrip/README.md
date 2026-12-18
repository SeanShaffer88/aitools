# Synthetic Registry Export Round Trip

On Windows, run:

    pwsh -NoProfile -File ./Test-RegistryExportRoundTrip.ps1

The default uses a generated synthetic export. For another exporter, make one disposable uninstall registration with this exact key and three values:

    HKCU\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\AitoolsSyntheticBackupFixture
    DisplayName     String    Synthetic backup fixture
    FixtureDword    DWORD     74565
    FixtureBinary   Binary    09 08 07 00

Select that test entry in the exporter, then pass its export:

    pwsh -NoProfile -File ./Test-RegistryExportRoundTrip.ps1 -ExportPath ./registration.reg.txt

The harness rejects unexpected keys and values before import. It rewrites the fixture header to a unique key under the current user's Aitools test area and checks that Windows restores the exact data and types. It removes that generated key and its temporary file, but does not remove the separate source fixture you created. Use a disposable user profile or VM for qualification. This checks three value types and one synthetic key. It does not validate a registry export from a real application, access controls, nesting, the 32-bit registry view, or real uninstall and recovery.
