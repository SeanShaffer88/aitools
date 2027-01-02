# AppWrap 1.15.1 close-out

- [PR #123](https://github.com/SeanShaffer88/AppWrap/pull/123) merged to main. The [release](https://github.com/SeanShaffer88/AppWrap/releases/tag/v1.15.1) tag points to tested source d84416476fcc5ee656acf33a65cdeb85d806a8e1.
- [Staging run 50207674778](https://github.com/SeanShaffer88/AppWrap/actions/runs/50207674778) supplied the exact published MSI, PortableApps installer and Sample. The public downloads matched their tested SHA-256 values.
- Windows 11 x64: MSI upgrade and removal retained both user fixtures. PortableApps upgrade, folder move, and clean exit passed. Sample refused a wrong key and accepted the reviewed key in simulation. Ribbon passed install, cancel and uninstall but remains a preview.
- The portable fix retries transient Windows file locks only in the existing disposable cache folders. A lasting lock stays visible as pending cleanup. The existing regression tests are in the [AppWrap portable launcher](https://github.com/SeanShaffer88/AppWrap/blob/d84416476fcc5ee656acf33a65cdeb85d806a8e1/crates/portable-launcher/src/main.rs).
- No production compiler change. Next: a single per-user packaging pilot with the existing CrimsonInstall job available for rollback. Do not assume migration support for every app or custom install location.
