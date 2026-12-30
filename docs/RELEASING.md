# Windows release packages

The [Windows release workflow](../.github/workflows/windows-release.yaml) builds
one ZIP containing the game, SDL 3, the Dethrace GT assets, the model viewer and
the standalone `dethrace-launcher.exe`. The launcher bundles Python, Tk and
Pillow, so players do not need a Python installation.

## Publishing from CI

Push a tag whose name matches `v*-overdrive`, for example:

```sh
git tag v0.12.1-overdrive
git push origin v0.12.1-overdrive
```

The tag runs the workflow on `windows-latest`. It builds a Release configuration,
runs CTest, builds the launcher with PyInstaller, creates the ZIP with CPack,
checks the launcher and Test Drive from the extracted package, and uploads
`SHA256SUMS.txt`. If the GitHub release does not exist yet, the workflow creates
it and adds the commit-generated notes after a short Windows-build summary. If
the release already exists, the workflow replaces its ZIP and checksum assets.

You can also run the workflow manually from the Actions tab. Manual runs upload
the ZIP and checksum as workflow artifacts without creating a release.

## Building a release locally

On Windows, install the launcher build tools once:

```powershell
python -m pip install -r tools/requirements-launcher-build.txt
```

Make SDL 3 discoverable to CMake (for example with `CMAKE_PREFIX_PATH`), then
configure, build and package:

```powershell
cmake -S . -B build -DDETHRACE_INSTALL=ON -DDETHRACE_BUNDLE_LAUNCHER=ON `
  -DDETHRACE_PACKAGE_PLATFORM=Windows -DDETHRACE_PACKAGE_ARCH=x64
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
cpack --config build/CPackConfig.cmake -C Release
```

The resulting ZIP is in `build\dist` and includes `dethrace-launcher.exe`. If
your PyInstaller installation is in a separate interpreter, pass it with
`-DPython3_EXECUTABLE=<path-to-python>`. The launcher target can also be built on
its own with `--target dethrace_launcher`.

To verify a package manually, extract it and run:

```powershell
.\dethrace-launcher.exe --check
```

The check exits with status 0 when the game executable, model viewer files and
bundled Python/Tk components are available.
