# Third-party notices

My Nas for Windows includes the Qt desktop interface and a native Go networking and SMB helper.

## Qt and PySide6

The Windows interface uses Qt 6, PySide6, Shiboken6, Qt Multimedia, and Qt PDF. The pinned Python package is PySide6 6.11.2. The applicable Qt license texts supplied with the source are [`LGPL-3.0.txt`](licenses/LGPL-3.0.txt) and [`GPL-3.0.txt`](licenses/GPL-3.0.txt).

Qt/PySide source and license references:

- [PySide source repository](https://code.qt.io/pyside/pyside-setup.git/)
- [Qt source repository](https://code.qt.io/qt/qtbase.git/)
- [Qt for Python licensing information](https://doc.qt.io/qtforpython-6/licenses.html)

The Windows package dynamically loads the Qt libraries. The application source, pinned Python requirements, and build command are included in this repository. The build uses the same-source Qt packages listed in `requirements.txt`; consult the included license texts and upstream licensing information for the applicable terms.

## Native Go helper

The helper is built from `software/android/native` using the versions pinned in `go.mod`: Go 1.27.3 and Tailscale 1.104.4. The Go module also includes the repository's local `go-smb2` v1.1.0 fork, whose upstream BSD 3-Clause license is retained at [`third_party/go-smb2/LICENSE`](../../android/native/third_party/go-smb2/LICENSE). The fork's small CLOSE-context change is described in [`MYNAS-PATCH.md`](../../android/native/third_party/go-smb2/MYNAS-PATCH.md).

The pinned Tailscale module's source license is [BSD 3-Clause](https://github.com/tailscale/tailscale/blob/v1.104.4/LICENSE). The native Go dependency graph also includes other upstream packages and the Go standard library. During a Windows build, `build_native.py` collects the license, notice, copying, and patent text files present in the pinned modules and Go toolchain into `native-licenses.txt`; `build.py` bundles that generated file with the executable. Its contents are generated from the build's resolved modules, so retain the generated file that accompanies each built distribution.

## Logo

The bundled avatar is the GitHub profile image of TranDangKhoaAutomation, used at the owner's request: [GitHub profile](https://github.com/TranDangKhoaAutomation), [original image](https://avatars.githubusercontent.com/u/113368148?v=4). The installed application uses its local copy and does not fetch the image at startup.
