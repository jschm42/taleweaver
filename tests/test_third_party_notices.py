"""License check and license texts of the Python packages in a packaged version."""

from email.message import Message
from pathlib import Path
from types import SimpleNamespace

from packaging.requirements import Requirement

from scripts import third_party_notices as notices


def _package(tmp_path: Path, files: dict[str, str], **metadata: str) -> SimpleNamespace:
    for name, content in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    headers = Message()
    for key, value in metadata.items():
        headers[key.replace("_", "-")] = value
    return SimpleNamespace(
        version="1.0",
        metadata=headers,
        files=[Path(name) for name in files],
        locate_file=lambda entry: tmp_path / entry,
    )


def test_shipped_packages_have_no_license_problems():
    packages = notices.shipped_packages(notices.runtime_requirements())

    assert {"fastapi", "starlette", "pywhispercpp"} <= packages.keys()
    assert "pytest" not in packages
    assert notices.find_problems(packages) == []


def test_follows_extras_of_a_requirement():
    packages = notices.shipped_packages([Requirement("uvicorn[standard]")])

    assert "websockets" in packages


def test_reports_gpl_library_inside_a_permissive_package(tmp_path):
    package = _package(
        tmp_path,
        {"LICENSE.txt": "BSD text", "av.libs/libx264-165.dll": "", "av/x264.py": ""},
        License_Expression="BSD-3-Clause",
    )

    problems = notices.find_problems({"av": package})

    assert problems == ["av: contains libx264-165.dll, which must not be bundled"]


def test_reports_gpl_license_and_missing_text(tmp_path):
    gpl = _package(tmp_path / "gpl", {"COPYING": "text"}, License_Expression="GPL-3.0-only")
    bare = _package(tmp_path / "bare", {"bare.py": ""}, License_Expression="MIT")

    problems = notices.find_problems({"gpl": gpl, "bare": bare})

    assert len(problems) == 2
    assert "GPL-3.0-only" in problems[0]
    assert "licenses/bare.txt" in problems[1]


def test_lgpl_is_allowed(tmp_path):
    package = _package(tmp_path, {"LICENSE": "text"}, License_Expression="LGPL-2.1-or-later")

    assert notices.find_problems({"lib": package}) == []


def test_notices_contain_our_additional_text():
    packages = notices.shipped_packages([Requirement("pywhispercpp")])

    text = notices.render_notices(packages)

    assert "The ggml authors" in text
    assert "GCC Runtime Library Exception" in text.replace("\n", " ")
