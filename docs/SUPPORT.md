# Supported systems and pinned parts

Read from the linked official sources on 2026-12-23. **Tested** means that a check of this project ran there and passed.
**Proposed** means that we plan to support it and have not run it. Nothing here is a promise about a released product.

**Windows 11 is what we support.** Windows 10 from version 2004 may work; nobody has tried it, and Microsoft ended its support in October 2025.

The app's Help (F1) says under **Fix a problem** what to do when a part from Microsoft is missing or the model does not download. Somebody whose app is not
installed or does not open cannot read it there; [README.md](../README.md#help) says that part.

## Windows

| System | Verdict | Vendor status |
|---|---|---|
| Windows 11 26H2, x64 | Proposed, main target | Updates until 2028-10-10 (Home, Pro), 2029-10-09 (Enterprise) [1]. Not yet in the .NET 10 list [3] |
| Windows 11 25H2, x64 | Proposed, main target | Until 2027-10-12 and 2028-10-10 [1] |
| Windows 11 26H1, x64 and ARM64 | Proposed, later | Only for new devices. Until 2028-03-14 and 2029-03-13 [1] |
| Windows 11 24H2, x64 | Proposed for Enterprise and LTSC | Home and Pro no longer get updates. Enterprise until 2027-10-12 [1] |
| Windows 11 on ARM64 | Proposed, later | Needs its own build and test. Running the x64 build in emulation is untested |
| Windows Server 2025, x64 | **Tested**, build machine only | GitHub image `windows-2025`, build 26100 [4]. A pass there is not a pass on a Windows 11 PC |
| Windows 10 from version 2004 (build 19041), x64 | Not supported, may work, not tried | General updates ended on 2025-10-14, paid extended updates only [2] |
| Windows 11 in S mode | Unsupported | It opens only apps from the Microsoft Store, and DENBOX AI is not there |
| Older Windows, 32-bit Windows | Unsupported, the installer refuses it | Not planned. Windows before build 19041 has no `GetNetworkConnectivityHint` [13], by which the app knows a connection that costs |

**Tested so far: only Windows Server 2025, build 26100, x64**, on 2026-12-23, with WebView2 158.0.4370.61 (check run 51431605737).
There the window opens, takes keys, keeps chats and ends cleanly. A very small model has answered questions typed into the window there (window run 51474917467, with a host on .NET 10). No Windows 11 PC has been used yet.

## Parts

| Part | Version to pin | Source and check | Licence | Support ends | Verdict |
|---|---|---|---|---|---|
| .NET Framework (Windows Forms) | 4.8 or 4.8.1, the one of Windows | Not shipped. By itself in the versions below [11] | Part of Windows | With Windows | Tested on the build machine: the host builds, and its window checks passed (check run 51479318850). Not yet with a model |
| System.Text.Json, with eight helpers | 10.0.16, helpers in `parts.json` | NuGet, SHA-512 of each package | MIT | 2028-11-14, with .NET 10 | The same. Shipped |
| .NET SDK | 10.0.405 | [5] | MIT | 2028-11-14 | Builds the host only. Nothing of it ships |
| .NET 10 as the host's own | 10.0.16 | [5] | MIT, `coreclr.dll` under Microsoft's .NET Library License [12] | 2028-11-14 | Used until 2026-12-23. An ordinary PC does not have it |
| WebView2 SDK | 1.0.4402.50 | NuGet `Microsoft.Web.WebView2` [6] | Microsoft, `LICENSE.txt` in the package | Follows Edge | Tested on the build machine |
| WebView2 Runtime | Evergreen, updated by Microsoft | Part of Windows 11. An app must still check that it is there [7] | Microsoft software terms | Follows Edge | Proposed. A fixed copy adds over 250 MB and stops automatic fixes |
| Python for Windows | 3.12.16, build 20261211, x64 | python-build-standalone, `SHA256SUMS` of the release [8] | PSF-2.0, with others in its licence files | Security fixes until 2028-10 [9] | Tested on the build machine: same version and publisher as the Mac app |
| Python 3.14 | 3.14.11 | [8] | same | 2030-10 | Not chosen now: would differ from the Mac app |
| llama.cpp, CPU x64 | 1.2.0, build `b13368`, the one of the Mac app | Built by us from its source with llvm-mingw 20260616 (LLVM 22.1.8), `engines/build.json`; every file by its hash, `engines/built.json` | MIT, with others in `licences/texts/llama` | None stated. Several builds a day | Tested on the build machine ([ENGINES.md](ENGINES.md)) |
| llama.cpp, Vulkan x64 | build `b13642` as reference, no choice made | GitHub release, SHA-256 per file [10] | MIT | same | Proposed. Needs a real GPU test (W19) |
| llama.cpp, CUDA 12.4 and 13.5 x64 | same, plus a `cudart` file | same | MIT. NVIDIA's terms for `cudart` must be read before shipping it | same | Proposed. Needs a real GPU test (W19) |
| llama.cpp for ARM64, ROCm, SYCL, OpenVINO, OpenCL | exist upstream | same | MIT, plus vendor parts | same | Not planned |

.NET Framework comes with these versions of Windows [11]: **4.8.1** with Windows 11 22H2, 23H2, 24H2 and 25H2 and with Windows Server 2025; **4.8** with Windows 11 21H2, with
Windows 10 1903 to 22H2 and with Windows Server 2022. Microsoft's list does not name Windows 11 26H1 and 26H2 yet; it says that there is no plan to take it out of Windows.
Windows 10 1809 and Windows Server 2019 have 4.7.2. There Windows itself says which version is missing when the app is started.

python-build-standalone, where our Python comes from, says that its Windows builds need Microsoft's C++ runtime (read on 2026-12-23). DENBOX AI takes the two
files of it that lie beside `python.exe` out again and uses the runtime of Windows, so a PC without Microsoft's Visual C++ Redistributable has to get it from Microsoft first.
The programs of Python have code of Microsoft inside, too; the licence text of Python says under which terms they may be passed on (`runtime\LICENSE.txt`,
"Additional Conditions for this Windows binary build"), and `installer/TERMS.txt` passes these terms on.

SHA-256 of the Python file, and of llama.cpp's own finished package, which the app does not use:

```
7e10570ab4d0c7b21560f86ddf8b2214f4192a9ec4428c57b8250adab68755cd  cpython-3.12.16+20261211-x86_64-pc-windows-msvc-install_only_stripped.tar.gz
fc193cab4a3bc2b927936e15d541736d66e7b29946ce5e64304bf9ea42aaafb6  llama-b13642-bin-win-cpu-x64.zip
```

They are copied from the publishers' lists. Every build downloads the Python file and compares it. The llama.cpp file was not downloaded. llama.cpp marks these
numbered builds as pre-releases; its stable release v1.2.0 of 2026-12-16 lists no Windows file of its own.

## Sources

1. <https://learn.microsoft.com/en-us/windows/release-health/windows11-release-information> (page dated 2026-12-12)
2. <https://learn.microsoft.com/en-us/windows/release-health/release-information>
3. <https://github.com/dotnet/core/blob/main/release-notes/10.0/supported-os.md>
4. <https://github.com/actions/runner-images/blob/main/images/windows/Windows2025-Readme.md> (image 20261213.363.1)
5. <https://builds.dotnet.microsoft.com/dotnet/release-metadata/releases-index.json>
6. <https://www.nuget.org/packages/Microsoft.Web.WebView2/1.0.4402.50>
7. <https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/distribution>
8. <https://github.com/astral-sh/python-build-standalone/releases/tag/20261211>
9. <https://peps.python.org/api/release-cycle.json>
10. <https://github.com/ggml-org/llama.cpp/releases/tag/b13642>
11. <https://learn.microsoft.com/en-us/dotnet/framework/install/versions-and-dependencies> (page dated 2026-03-30)
12. <https://github.com/dotnet/core/blob/main/license-information-windows.md>
13. <https://learn.microsoft.com/en-us/windows/win32/api/netioapi/nf-netioapi-getnetworkconnectivityhint>
