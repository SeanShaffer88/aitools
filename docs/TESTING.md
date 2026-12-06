# Testing

## GDScript unit tests (gdUnit4)

1. Install the [gdUnit4](https://github.com/MikeSchulze/gdUnit4) addon into
   `addons/gdunit4/` of your game project.
2. Put tests in `test/` (e.g. `test/test_player.gd` extending `GdUnitTestSuite`).

```bash
bash tools/testing/run-gdunit.sh --project .
```

Falls back to a headless import smoke check (`tools/godot/validate-project.sh`)
if the addon is missing, and says so.

## Native (C/C++) tests

- Build with CMake tests enabled:
  `tools/android-ndk/configure-cmake-android.sh --project native --build-type Debug`
  then run ctest in the build dir (host) or push the test binary to a device.
- Frameworks: [googletest](https://github.com/google/googletest) (see
  `docs/RESOURCES.md`); fetch via CPM.cmake.

## CI

Add `tools/testing/run-gdunit.sh` to your game's CI workflow before the export
step so broken tests block releases. The repo's own script linting runs in
`tools/ci/workflows/lint-scripts.yml`.
