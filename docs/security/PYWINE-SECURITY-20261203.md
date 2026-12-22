# PyWine 3.14.10-v1 Xray follow-up

The supplied rcamarda390 v1 export lists 2,979 component rows, with 97 scored
9.0 or higher. The digest and installed versions are absent from the export.
The separate tobix/pywine export is a different image.

The pinned Wine base installs Weston and Xwayland for its Wayland wrapper.
This candidate keeps Xvfb for headless packaging, retains the wrapper command
name, and removes the Wayland compositor and FreeRDP packages. APT must reject
a removal plan that takes out anything outside the explicitly reviewed package
set. CI checks that the target packages are absent and runs offline PyInstaller
packaging and execution through the replacement wrapper. Wayland-native
workloads require the prior image or a separate runtime.

All 191 FreeRDP advisory IDs from the export were open for Trixie in the Debian
tracker snapshot. FFmpeg remains in scope for later investigation because the
Wine base explicitly installs i386 FFmpeg libraries alongside Wine's multimedia
dependencies. Of 204 matching FFmpeg IDs, 203 were open and one was undetermined
for Trixie. Windows pip and setuptools were already pinned in the v1 recipe.
Package annotations alone cannot distinguish Windows installations, embedded
copies, or which image layer Xray matched.

Compare the next Xray export by digest and architecture. Inherited-layer
findings may persist even when the packages are absent from the final
filesystem. All v1 findings remain pending Xray verification.

Implemented by Codex (GPT-6).

## PyWine 3.14.10-v2 Xray follow-up

The v2 export lists 2,361 component rows, including 53 scored 9.0 or higher.
The exported digest and installed versions are unavailable. FFmpeg accounts for
1,428 rows across seven packages and 204 advisory IDs.

Revision 3 starts from a fresh, digest-pinned Debian Trixie slim base and
installs the signed, version-pinned upstream WineHQ packages for amd64 and i386
with Xvfb. The previous base's optional multimedia package list is omitted.
WineHQ requires Debian's ALSA plugins, which depend on libavcodec61,
libavutil59 and libswresample5. Those dependencies stay. The offline smoke
test asserts that libavfilter10, libavformat61, libpostproc58 and libswscale8
are absent and still compiles and runs a Windows executable via PyInstaller.

Source evidence: the [previous base package list][base], the
[WineHQ Trixie index][winehq], and the [ALSA package dependencies][alsa].
The Xray outcome remains pending for the new digest.

[base]: https://github.com/webcomics/wine-docker/blob/main/wine-dependencies.txt
[winehq]: https://dl.winehq.org/wine-builds/debian/dists/trixie/main/
[alsa]: https://packages.debian.org/trixie/libasound2-plugins
