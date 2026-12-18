# MSI inventory fixture

Use this synthetic fixture to test installed-app discovery and interactive uninstall in an isolated Windows 11 x64 guest. It contains one text file in the current-user Local AppData folder and a test registry marker. It has no custom actions.

With WiX already installed, build it from this directory. Put the output in a separate test folder:

    wix build -arch x64 fixture.wxs -o <scratch-folder>/Fixture.msi

Copy the MSI to a test guest. Before installing, check the fixed product code in fixture.wxs is absent. Install through Windows Installer under the test user. Confirm both the payload and the installed registration. Do not infer per-user or machine MSI scope from the Add/Remove Programs registry hive; query Windows Installer for the product context.

Run cancel first: the product and payload must remain. Then confirm uninstall and check that the registration and payload are gone while an unrelated file remains unchanged. Restore the guest snapshot when finished. Do not install the fixture on a production computer.

This fixture covers a simple per-user x64 MSI, not per-machine elevation, upgrades, custom actions, or installers that intentionally retain data.
