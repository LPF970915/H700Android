"""Only private regular-file fixtures. No mounts, disks, GPT writes or real reboot."""
from pathlib import Path
import hashlib
import os
import struct
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).with_name("grow_userdata.sh")
GROUP = 32768
SEED = 160 * GROUP


def harness():
    src = SCRIPT.read_bytes()
    if b"\r" in src or not src.endswith(b"\n"):
        raise ValueError("ramdisk source must use LF")
    script = src.decode().replace("helper=/grow/roc-grow-userdata-gpt", "helper=fixture_helper")
    script = script.replace("/grow/e2fsck_static", "fixture_check")
    script = script.replace("/grow/roc-resize2fs-static", "fixture_resize")
    script = script.replace("/sys/class/block/", "./").replace("[ -b ", "[ -f ")
    script = script.replace("sync;", "fixture_sync;").replace("\nsync\n", "\nfixture_sync\n")
    script = script.replace("reboot -f", "fixture_reboot").replace("sleep 1", "fixture_tick")
    for token in ("/grow/", "/sys/", "/dev/mmc", "reboot -", "[ -b "):
        if token in script:
            raise ValueError("unmocked boot operation " + token)
    return script


MOCKS = r"""
fixture_helper() {
    echo "$1" >> trace
    case "$1" in
        --check)
            echo "ROC_USERDATA_TARGET_SECTORS=$SECTORS"
            if [ -f applied ]; then return "$READBACK"; else return "$CHECK"; fi ;;
        --apply) : > applied; return "$APPLY" ;;
        --check-volume)
            if [ "$VOLUME" != 0 ]; then return "$VOLUME"; fi
            current=$BEFORE
            if [ -f resized ]; then current=$AFTER; fi
            echo "ROC_EXT4_BLOCKS=$current TARGET=$TARGET"
            [ "$current" = "$TARGET" ] || return 4 ;;
        *) exit 99 ;;
    esac
}
fixture_check() { echo fsck >> trace; return "$FSCK"; }
fixture_resize() { echo resize >> trace; : > resized; return "$RESIZE"; }
fixture_sync() { echo sync >> trace; }
fixture_reboot() { echo reboot >> trace; }
fixture_tick() {
    echo tick >> trace
    if [ "$READY" = delayed ]; then echo "$SECTORS" > diskp7.size; fi
}
"""


def run_mock(before, target, *, after=None, group_size=GROUP, reserved=9, compat=0x3c,
             incompat=0x242, ro=0x6b, **overrides):
    env = dict(BEFORE=before, AFTER=target if after is None else after, TARGET=target,
               SECTORS=target * 8 + 5, CHECK=0, APPLY=0, READBACK=0, VOLUME=0,
               FSCK=0, RESIZE=0, READY="yes")
    env.update(overrides)
    info = bytearray(2048)
    struct.pack_into("<6I", info, 1044, 0, 2, 2, group_size, group_size, 8192)
    struct.pack_into("<H", info, 1024 + 88, 256)
    struct.pack_into("<3I", info, 1024 + 92, compat, incompat, ro)
    struct.pack_into("<H", info, 1024 + 206, reserved)
    with tempfile.TemporaryDirectory(prefix="roc-volume-") as folder:
        root = Path(folder)
        for n in ("diskp5", "diskp6"):
            (root / n).touch()
        (root / "diskp7").write_bytes(info)
        seen = env["SECTORS"] if env["READY"] == "yes" else 19
        (root / "diskp7.size").write_text(str(seen) + "\n")
        script = harness().replace('/size"', '.size"')
        result = subprocess.run(["/bin/sh", "-s", "--", "disk"], cwd=root,
                                env={k: str(v) for k, v in env.items()},
                                input=MOCKS + script, text=True, capture_output=True, timeout=4)
        return result, (root / "trace").read_text().splitlines()


class GrowUserdata(unittest.TestCase):
    def test_normal_and_repeat(self):
        for size in [63_864_569_856, *(n * 10**9 for n in (128, 256, 512, 1000)),
                     *(n * 1024**3 for n in (128, 256, 512, 1024, 2048))]:
            target = (size // 512 - 21405696 - 3) // 8
            with self.subTest(size=size):
                result, trace = run_mock(SEED, target, CHECK=4, READY="delayed")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(trace, ["--check", "--apply", "--check", "tick",
                                         "--check-volume", "fsck", "resize", "--check-volume", "sync"])
                result, trace = run_mock(target, target)
                self.assertEqual((result.returncode, trace), (0, ["--check", "--check-volume"]))

    def test_only_unusable_last_group(self):
        for group, overhead in [(900, 564), (729, 564+1+6+9), (625, 564+1+5+9),
                                (343, 564+1+3+9), (768, 564)]:
            full = group * GROUP
            for tail in [1, 64, overhead-1, overhead, overhead+1, GROUP-1]:
                with self.subTest(group=group, tail=tail):
                    target = full + tail
                    result, trace = run_mock(SEED, target, after=full, FSCK=1)
                    self.assertEqual(result.returncode == 0, tail < overhead, result.stderr)
                    self.assertEqual(trace.count("resize"), 1)
                    result, trace = run_mock(full, target)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual("resize" in trace, tail >= overhead)

    def test_fail_closed(self):
        full = 900 * GROUP
        for kwargs in [dict(CHECK=1), dict(CHECK=4, APPLY=1), dict(CHECK=4, READBACK=4),
                       dict(READY="never"), dict(VOLUME=1), dict(FSCK=2), dict(FSCK=4),
                       dict(RESIZE=1), dict(after=full-1), dict(after=full+1),
                       dict(SECTORS="bad"), dict(SECTORS=full*8), dict(group_size=16384),
                       dict(incompat=0x80), dict(incompat=0x10), dict(ro=0x200),
                       dict(compat=0x200), dict(reserved=1025)]:
            with self.subTest(kwargs=kwargs):
                result, trace = run_mock(SEED, full+64, **(dict(after=full) | kwargs))
                self.assertNotEqual(result.returncode, 0)
                if "READY" in kwargs:
                    self.assertEqual(trace.count("tick"), 30)
                    self.assertNotIn("--check-volume", trace)
                if not ({"after", "RESIZE", "group_size", "compat", "incompat", "ro", "reserved"} & kwargs.keys()):
                    self.assertNotIn("resize", trace)
                self.assertNotIn("reboot", trace)

    def test_kernel_refresh_needs_reboot(self):
        result, trace = run_mock(SEED, SEED*2, CHECK=4, APPLY=4)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(trace, ["--check", "--apply", "sync", "reboot"])


def arm64_smoke(nodes):
    """Replay a tiny real ext4 grow with known combo1 tools and a fake kernel view."""
    pins = {
        "roc-grow-userdata-gpt": "edcd9e8d5aad745b501a576434586ed2c1fc2d8ff3796b610058aa029e38421d",
        "e2fsck_static": "9e1b2d56f4a9d603438272baf0060fc5bcb334d10365a8e01dd9e3b1c9e21949",
        "roc-resize2fs-static": "99450f8bd604bb3891655d659517d83734c16daebb73582aba33cca5bbbf56fe",
    }
    if not __debug__ or any(hashlib.sha256(nodes["grow/" + n]).hexdigest() != h for n, h in pins.items()):
        raise ValueError("Unexpected ARM64 storage tools or disabled test assertions")
    helpers = r"""
fixture_helper() {
    case "$1" in
        --check) echo "ROC_USERDATA_TARGET_SECTORS=$SECTORS" ;;
        --check-volume) /usr/bin/qemu-aarch64 ./roc-grow-userdata-gpt "$@" --image-test ;;
        *) exit 99 ;;
    esac
}
fixture_check() { /usr/bin/qemu-aarch64 ./e2fsck_static "$@"; }
fixture_resize() { echo resize >> trace; /usr/bin/qemu-aarch64 ./roc-resize2fs-static "$@"; }
fixture_sync() { :; }
fixture_reboot() { exit 99; }
fixture_tick() { exit 99; }
"""
    with tempfile.TemporaryDirectory(prefix="roc-ext4-") as directory:
        root = Path(directory)
        for name in pins:
            tool = root / name
            tool.write_bytes(nodes["grow/" + name])
            tool.chmod(0o700)
        for name in ("diskp5", "diskp6", "trace"):
            (root / name).touch()
        data = root / "diskp7"
        with data.open("xb") as out:
            out.truncate(GROUP * 4096)

        def run(*args, **kw):
            return subprocess.run(args, cwd=root, timeout=20, capture_output=True, text=True, **kw)

        def verify(blocks, target, code):
            check = run("/usr/bin/qemu-aarch64", "./roc-grow-userdata-gpt", "--check-volume",
                        data, "--image-test")
            assert check.returncode == code, check.stderr
            assert check.stdout.strip() == f"ROC_EXT4_BLOCKS={blocks} TARGET={target}"

        run("mke2fs", "-q", "-F", "-t", "ext4", "-b", "4096", "-I", "256", "-i", "16384",
            "-g", "32768", "-L", "userdata", "-U", "cd5e86c5-155f-5d96-8e90-12ec44abf24a",
            "-O", "^orphan_file,^metadata_csum_seed,^metadata_csum,^64bit",
            "-E", "lazy_itable_init=1,lazy_journal_init=1", data, check=True)
        verify(GROUP, GROUP, 0)
        with data.open("r+b") as out:
            out.truncate((GROUP+64) * 4096)
        run("/usr/bin/qemu-aarch64", "./e2fsck_static", "-f", "-p", data, check=True)
        run("/usr/bin/qemu-aarch64", "./roc-resize2fs-static", data, check=True)
        verify(GROUP, GROUP+64, 4)  # Previous last command exited 4 after a successful resize.
        for target, expected, grows in [(GROUP+64, GROUP, 0), (2*GROUP+64, 2*GROUP, 1),
                                        (2*GROUP+563, 2*GROUP, 1), (2*GROUP+564, 2*GROUP+564, 2)]:
            with data.open("r+b") as out:
                out.truncate(target * 4096)
            sectors = str(target * 8)
            (root / "diskp7.size").write_text(sectors + "\n")
            for _ in range(2):
                result = run("/bin/sh", "-s", "--", "disk", env={"SECTORS": sectors},
                             input=helpers + harness().replace('/size"', '.size"'))
                assert result.returncode == 0, (result.stdout, result.stderr)
                verify(expected, target, 0 if expected == target else 4)
                assert (root / "trace").read_text().splitlines() == ["resize"] * grows
            run("e2fsck", "-f", "-n", data, check=True)
    return dict(original_status=4, boundaries=4, boots=8, real_resizes=2, physical_device=False)


if __name__ == "__main__":
    unittest.main()
