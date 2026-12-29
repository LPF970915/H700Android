"""Compile and test the isolated LeanbackIME experiment from locked Android 10 inputs."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile

from feedback_android import (HOST, JDK, JAVAC, NATIVE, OVERLAY, REPO, SDK, TOOL_PINS,
                              checked_dex, run, payload, normalize_dex, verify_cert, install_dex)
from feedback_review import digest, workspace, sha, regular, require, json_write
from feedback_image import IME_PREOPT

sys.path.insert(0, str(REPO/'tools/public_build'))
from common import keyboard_digest

NAME = 'LeanbackIME'
APP = 'system/app/LeanbackIME/LeanbackIME.apk'
APK_PIN = '7a8ae1ecbc3db3ba4ef2cf57fcaa5bdd0dc33dd2d6d66997b4c3c9ce7cbf6340'
CERT = '0c36c56fc987292638584955eb12d4fe93eaef265a2ca7964a1b431d521d9db0'
CHECKSUM = 'system/etc/rgsp/leanback.sha256'
DICTIONARY = 'system/etc/rgsp/roc-pinyin.tsv.gz'
DEVICE = OVERLAY/'device/roc/roc_os_release_candidate'
DICT = DEVICE/'configs/roc-pinyin.tsv.gz'
PKG = 'com/android/inputmethod/leanback'
ROOT = Path('packages/inputmethods')/NAME
XML = NATIVE/ROOT/'res/xml'
SRC = OVERLAY/ROOT/'src'/PKG
CTRL = NATIVE/ROOT/'src'/PKG/'LeanbackKeyboardController.java'
BUILD = (Path('/home/lpf/roc-h700-chinese-ime-20261118-v4/cache-upper/soong/.intermediates')
         /ROOT/NAME/'android_common')
JAR = BUILD/'javac/LeanbackIME.jar'
ORIGINAL = BUILD/'LeanbackIME.apk'
ANDROID = NATIVE/'prebuilts/sdk/29/system/android.jar'
BIN = NATIVE/'prebuilts/build-tools/linux-x86/bin'
SOURCES = {
    SRC/'LeanbackKeyboardContainer.java': 'd85ca88b192117dfcba1e3f4e9c9f104673b82fd7e9c5b831602f7f66064d8b2',
    SRC/'service/LeanbackImeService.java': '26577a74d840741ca5b59ffb775d473b37c71481f5072002753508dec08fd7f2',
    SRC/'PinyinDictionary.java': 'a96370d30b5a642bfb6054effb88c59e8476b44905bad3ae81643eb85f0a6953',
}
PINS = {
    **{NATIVE/k: v for k, v in TOOL_PINS.items()}, **SOURCES, ORIGINAL: APK_PIN,
    JAR: '857b2290606f6fc070531c07a4e538b50bfc7fc83bf7e9c6fe21e9c18de68c54',
    ANDROID: 'd6163a3aff8f6ddb96f873a1ea29f4c838cac1c78b3f27f1f6598b541d25f74f',
    HOST/'bin/d8': '00584eecd4b24513003af36167c69584513a2dd4828657d0543384489a735763',
    HOST/'framework/d8.jar': 'd3c7cb526b3f7177c2bd020c39ff5c2afe5e1c35da42fcb89df2c2407834c8d4',
    DICT: '50ac45e3513fb2a1943d14fff36b0fb529ed1db5f42a0d2bab97cfa264ca739b',
    XML/'qwerty_us.xml': '6f7cf6b0d08a6519f5c0a18e403d4d0ee47c4bcf2e053fc582b50f46d6d556ea',
    XML/'sym_eu.xml': 'c5d5e1a51b0ec75377703e7fa9cc4192db6f4b8a1b0b0cf76fa5d5fb2d1dc43d',
    CTRL: 'ce1dcd2316d3cc9123134fe871822994dd374dd2be68f68231dd34cb1685121c',
    BIN/'ckati': 'e44fc70c340055875742ed6be95ebe246a4f150913b9687251b12d4e70025cf0',
    BIN/'ninja': '735b48f14a8061779857f226fd748ea64be1267ad6ce21279c6d1928f3de4f2b',
}
NEEDLES = ('EN → РУ', 'РУ → EN', 'йцукенгшщзх', 'roc-pinyin.tsv.gz', 'EN → 中', '中 → EN')
DEX_SHA = 'ac9b2f1990d2404b89388b487f20ad1ae5ae6d407cd3d4df7ce92433179bb01b'
BUILT_IME = '996701a4e610ccf237f7a91ecb687b5a477249e6a89bdbfae8a307e036987d93'


def host_tests(work):
    d = work/'ime-host'
    d.mkdir()
    def codes(layout):
        rows = [[int(key.attrib['{http://schemas.android.com/apk/res/android}codes'])
                 for key in row.findall('Key')] for row in ET.parse(XML/layout).getroot().findall('Row')]
        require(list(map(len, rows)) == [11]*4+[5], 'Unexpected grid')
        return sum(rows, [])
    require(set(map(ord, ',.!?@_-&')) <= set(codes('sym_eu.xml')), 'Missing symbols')
    controller = CTRL.read_text()
    entries = re.findall(r'public static final int ENTRY_TYPE_\w+ = \d+;', controller)
    require(len(entries) == 9, 'Input types')
    container = (SRC/'LeanbackKeyboardContainer.java').read_text()
    service = (SRC/'service/LeanbackImeService.java').read_text()
    def method(token):
        at = container.index('    '+token)
        return container[at:container.index('\n    }', at)+6]
    def between(s, a, b):
        at = s.index(a)
        return s[at:s.index(b, at)]
    methods = ['static boolean applyRussianLetters(', 'public boolean hasRussianKeyboard(',
               'public void selectRussian(', 'public void showAlphabet(', 'public static boolean supportsPinyin(',
               'public void onModeChangeClick(']
    init = between(container[container.index('    private void initKeyboards()'):],
                   '        if ("rgsp".equals(android.os.Build.DEVICE)',
                   '        if (isMatch(locale, LeanbackLocales.QWERTY_GB))')
    code = (Path(__file__).parent/'feedback_ime/KeyboardTest.java.in').read_text()
    snippets = {
        'INPUT_CODES': ','.join(map(str, codes('qwerty_us.xml'))), 'ENTRY_TYPES': '\n'.join(entries),
        'CONTAINER': '\n'.join(map(method, methods)),
        'INIT': init.replace('new Keyboard(mContext, R.xml.qwerty_us)', 'new Keyboard()'),
        'SERVICE': (between(service, '    private static final int PAGE_SIZE', '    private boolean isRgspConfirm')
                    +between(service, '    private String spellingLabel()', '    private void handleTextEntry(')),
        'START': between(service, '        mPinyinEditor = LeanbackKeyboardContainer.supportsPinyin(attribute);',
                         '        mSuggestionsFactory.onStartInput(attribute);'),
    }
    for key, value in snippets.items():
        placeholder = '/*'+key+'*/'
        require(code.count(placeholder) == 1 and value, 'Missing IME test snippet '+key)
        code = code.replace(placeholder, value)
    fixture = d/'KeyboardTest.java'
    fixture.write_text(code.replace('android.os.Build.DEVICE', 'device').replace('EditorInfo.TYPE_', 'TYPE_')
                       .replace('& EditorInfo.IME_FLAG_FORCE_ASCII', '& IME_FLAG_FORCE_ASCII'))
    run(JAVAC, '-source', '8', '-target', '8', '-proc:none', '-encoding', 'UTF-8', '-classpath',
        ANDROID, '-d', d, fixture, SRC/'PinyinDictionary.java')
    result = run(JDK/'bin/java', '-Xmx512m', '-cp', d, 'KeyboardTest', DICT, capture=True).strip()
    print(result, flush=True)
    checks = int(re.fullmatch(r'Keyboard checks: (\d+)', result)[1])
    require(checks >= 334, 'Incomplete input test')
    return checks


def checksum_tests(work, replacement):
    d = work/'ime-checksum'
    apk, stamp = d/'apps/LeanbackIME/LeanbackIME.apk', d/'check/leanback.sha256'
    apk.parent.mkdir(parents=True)
    mk = (DEVICE/'Android.mk').read_text()
    rule = mk[mk.index('$(LOCAL_BUILT_MODULE):'):mk.index('\n\n# This parent')]
    product = (DEVICE/'roc_os_release_candidate.mk').read_text()
    common = (DEVICE.parent/'rgsp/h700_rgsp.mk').read_text()
    require('LOCAL_MODULE := ROCLeanbackChecksum\n' in mk
            and 'LOCAL_MODULE_STEM := leanback.sha256\n' in mk
            and 'LOCAL_MODULE_PATH := $(TARGET_OUT_ETC)/rgsp\n' in mk
            and re.search(r'^PRODUCT_PACKAGES \+= .* ROCLeanbackChecksum$', product, re.M)
            and 'configs/leanback.sha256:' not in product
            and ('ifneq ($(TARGET_PRODUCT),roc_os_release_candidate)\nPRODUCT_COPY_FILES += '
                 'device/roc/rgsp/configs/leanback.sha256:$(TARGET_COPY_OUT_SYSTEM)/etc/rgsp/leanback.sha256\nendif')
            in common, 'Duplicate or inactive digest module')
    (d/'Makefile').write_text('LOCAL_BUILT_MODULE := check/leanback.sha256\nTARGET_OUT_APPS := apps\n'+rule+'\n')
    env = os.environ | {'PATH': str(NATIVE/'prebuilts/build-tools/path/linux-x86')+':'+os.environ['PATH']}
    shutil.copyfile(ORIGINAL, apk)
    target = stamp.relative_to(d)
    subprocess.run([BIN/'ckati', '--ninja', '--warn_real_to_phony', '--werror_real_to_phony', '-f', 'Makefile', target], cwd=d, check=True, env=env)
    def rebuild():
        subprocess.run([BIN/'ninja', '-j1', '-f', 'build.ninja', target], cwd=d, check=True, env=env)
        return keyboard_digest(apk, stamp)
    require(rebuild() == APK_PIN, 'Original checksum')
    shutil.copyfile(replacement, apk)
    try:
        keyboard_digest(apk, stamp)
    except ValueError:
        pass
    else:
        raise ValueError('Stale checksum accepted')
    # This BSP's Ninja compares whole-second mtimes. Make the test reproducible
    # even when the fixture writes both files within a single clock tick. The
    # receipt and packer above still reject mismatched same-second outputs.
    previous = int(apk.stat().st_mtime) - 2
    os.utime(stamp, (previous, previous))
    require(rebuild() == sha(replacement) != APK_PIN, 'Incremental checksum')
    return dict(ckati=True, ninja_rebuilt=True, stale_rejected=True)


def compile_dex(work):
    d, out, jar = work/'ime-javac', work/'ime-d8', work/'ime.jar'
    d.mkdir()
    out.mkdir()
    run(JAVAC, '-source', '8', '-target', '8', '-encoding', 'UTF-8', '-g:source,lines', '-proc:none',
        '-sourcepath', '', '-classpath', f'{JAR}:{ANDROID}', '-d', d, *SOURCES)
    stems = {p.relative_to(OVERLAY/ROOT/'src').with_suffix('').as_posix() for p in SOURCES}
    def changed(name):
        return name.removesuffix('.class').split('$')[0] in stems
    files = {p.relative_to(d).as_posix():p for p in d.rglob('*.class')}
    require(all(map(changed, files)) and all(stem+'.class' in files for stem in stems),
            'Unexpected IME classes')
    with zipfile.ZipFile(JAR) as old, zipfile.ZipFile(jar, 'x') as new:
        require(all(stem+'.class' in old.namelist() for stem in stems), 'Incomplete classpath')
        for name in old.namelist():
            if name.endswith('.class') and not changed(name):
                new.writestr(zipfile.ZipInfo(name), old.read(name))
        for name, file in sorted(files.items()):
            new.writestr(zipfile.ZipInfo(name), file.read_bytes())
    run(HOST/'bin/d8', '-JXmx1024M', '--min-api', '29', '--lib', ANDROID, '--output', out, jar)
    return checked_dex(out, *NEEDLES)


def build(work):
    for path, pin in PINS.items():
        require(sha(regular(path)) == pin, 'Unexpected input '+path.name)
    verify_cert(ORIGINAL, CERT)
    checks = host_tests(work)
    dex = compile_dex(work)
    print('IME DEX SHA-256: '+digest(dex), flush=True)
    require(digest(dex) == DEX_SHA, 'IME code lock')
    d = work/'ime-signed'
    d.mkdir()
    apk = install_dex(d, ORIGINAL, APP, dex)
    print('IME APK SHA-256: '+sha(apk), flush=True)
    require(sha(apk) == BUILT_IME, 'IME APK lock')
    tests = dict(host_checks=checks, checksum=checksum_tests(work, apk),
                 apk_sha256=sha(apk), dex_sha256=DEX_SHA, hardware_verified=False)
    return apk, tests


def prepare(work, system, vendor):
    require(keyboard_digest(system/APP, system/CHECKSUM) == APK_PIN, 'Unexpected input keyboard')
    apk, tests = build(work)
    checksum = work/'leanback.sha256'
    checksum.write_bytes((BUILT_IME+'\n').encode('ascii'))
    return dict(system={'/'+APP:apk, '/'+CHECKSUM:checksum}, vendor={}), tests


def audit(system, vendor):
    apk = system/APP
    require(keyboard_digest(apk, system/CHECKSUM) == BUILT_IME, 'Keyboard mismatch')
    require(all(not (system/p[1:]).exists() for p in IME_PREOPT), 'Stale keyboard preopt')
    require(sha(regular(system/DICTIONARY)) == PINS[DICT], 'Pinyin dictionary drift')
    verify_cert(apk, CERT)
    info = run(SDK/'bin/aapt', 'dump', 'badging', apk, capture=True)
    require("name='com.android.inputmethod.leanback' versionCode='100' versionName='1.00-aosp'" in info,
            'Keyboard package or version change')
    dex = payload(apk)['classes.dex']
    require(digest(dex) == DEX_SHA and normalize_dex(dex, *NEEDLES) == dex, 'Unexpected keyboard DEX')
    return dict(apk_sha256=BUILT_IME, cert_sha256=CERT, dex_sha256=DEX_SHA, obsolete_removed=len(IME_PREOPT),
                dictionary_sha256=PINS[DICT], keyboard_checksum_matches=True, russian_opt_in=True)


if __name__ == '__main__':
    workdir, output = workspace()
    _, result = build(workdir)
    json_write(output/'ime.json', result)
