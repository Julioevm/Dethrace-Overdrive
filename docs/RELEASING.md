# Windows and Linux release packages

The [portable release workflow](../.github/workflows/windows-release.yaml) builds
a Windows x64 ZIP and a native Linux x64 tar.gz. Both include the game, SDL 3,
the Dethrace GT assets, model viewer and standalone launcher. Linux packages
are built against Ubuntu 22.04, with the shared SDL runtime next to the game.
The standalone launcher bundles Python, Tk and Pillow, so players do not need
a Python installation. The Linux tarball remains a fallback format until an
AppImage is available.

## Publishing from CI

Push a tag whose name matches `v*-overdrive`, for example:

```sh
git tag v0.12.1-overdrive
git push origin v0.12.1-overdrive
```

The tag builds on Windows and Ubuntu 22.04. Each job runs CTest, builds the
launcher with PyInstaller, packages with CPack and checks the launcher and
Test Drive from the extracted package. The publishing job waits for both
builds to pass and generates one checksum file for both packages. If the GitHub release does not exist yet, the workflow creates
it and adds the commit-generated notes after a short Windows-build summary. If
the release already exists, the workflow replaces its ZIP and checksum assets.

You can also run the workflow manually from the Actions tab. Manual runs upload
the platform archives as workflow artifacts without creating a release.

## Cross-platform CI

The general **Workflow** runs the Windows x86/x64, Linux x64/ARM64 and macOS
builds independently, so a failed architecture does not cancel the others.
These jobs compile, run CTest and package their artifacts; Overdrive's
separate **Portable releases** workflow publishes the supported Windows and
Linux x64 downloads.

The original byte-comparison job uses a legacy MSVC 4.2 toolchain and is no
longer a required check for Overdrive, which deliberately changes the game.
To run it for diagnosis, open Actions → Workflow → Run workflow and enable
`verify_decomp`. It can still fail on modern code; it does not run on
ordinary pushes or pull requests and no longer writes to the upstream
decompilation report repository.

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

## RecompLauncher preview (Windows and Linux x64)

Both portable packages include `recomplauncher.json` next to the
standalone launcher. This manifest requests the player's own fully installed
Carmageddon or Splat Pack directory (containing `DATA/GENERAL.TXT`). Play skips
the desktop launcher and starts the campaign. The game writes into its original
data tree, so managed play first copies only `DATA` and optional `MUSIC` into
`RECOMPLAUNCHER_DATA`. The original installation is never edited. Each selected
installation gets its own managed directory and empty `SAVEGAME` folder (the
engine writes slots as `SAVEGAME/SAVE0` etc.). Existing managed profiles without
the directory are repaired at launch; original save slots are not imported. The
managed directory is reused on future launches so local progress can survive updates. Selecting another source folder creates a separate
copy; moving existing managed saves or synchronizing them between computers is
not implemented. Do not copy original game files into the distributed ZIP.

The managed INI file is `RECOMPLAUNCHER_DATA/dethrace.ini`. Normal standalone
launches keep the existing preferences path and behavior.

To preview from a branch, run **Portable releases** manually (or use the
integration PR's artifact). No release is published for either kind of run.
Extract the artifact's ZIP, enable Developer tools in RecompLauncher, add the
extracted build, and inspect its Developer tab. Test the original campaign with
your own files, change the Handling setting, and check that progress survives
a second launch. The package also supports the asset-free smoke check from
PowerShell:

```powershell
$env:RECOMPLAUNCHER = "1"
$env:RECOMPLAUNCHER_DATA = Join-Path (Get-Location) "recompdata"
New-Item -ItemType Directory -Force $env:RECOMPLAUNCHER_DATA | Out-Null
Start-Process .\dethrace-launcher.exe -ArgumentList "--recomp-play --test" -Wait -PassThru
```

The preview is not a catalog listing or a claim of full support. The existing
upstream Dethrace catalog entry is a separate project. Confirm the launcher
integration and submit Overdrive separately before advertising availability.
