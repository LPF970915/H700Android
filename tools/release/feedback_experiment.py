"""Controlled experiments on copies of an independently verified feedback image.

Only Bluetooth, charger and combined experiments can add listed system/vendor files.
Never edit the parent, retained Android sources, an installed app or a device.
"""
import json
import os
from pathlib import Path
import re
import sys

from feedback_android import NATIVE
from feedback_image import (BUILD_PROP, DISPLAY_ID, FILE, HDMI_PREOPT, VERSION, WEB_PREOPT, readback, replace_files,
                            rewrite, tree_inventory, write_image)
from feedback_review import PARENT, json_write, require, verify, workspace


def variant(work, output, pin, suffix, prepare, audit, verify_only, preopt=None, populate=None):
    require(re.fullmatch('[a-z0-9]+', suffix), 'Unexpected version suffix')
    version = VERSION+'-'+suffix
    if verify_only:
        verify(work, output, pin, version=version, extra=audit)
        return
    paths, source = verify(work, output, pin)
    require(source['artifact'] == FILE, 'Derive experiments only from the general candidate')
    print('Preparing the isolated '+suffix+' experiment', flush=True)
    report = dict(schema=1, passed=False, version=version, parent_sha256=pin,
                  physical_device_tested=False, release_approved=False, full_android_rebuild=False)
    try:
        system, vendor = work/'system', work/'vendor'
        originals = {k:tree_inventory(work/k) for k in ('system','vendor')}
        changes, tests = prepare(work, system, vendor)
        report['preflight'] = tests
        require(set(changes) == {'system','vendor'} and BUILD_PROP not in changes['system'],
                'Variant may only change system/vendor payloads')
        changes['system'][BUILD_PROP] = rewrite(system/BUILD_PROP[1:], work/'version.prop', [
            ('ro.build.display.id='+DISPLAY_ID, 'ro.build.display.id=ROC_OS_ARM64_ver'+version),
            ('ro.roc.os.version='+VERSION, 'ro.roc.os.version='+version)])
        for part, payloads in changes.items():
            if populate is not None:
                require(suffix in ('btplus1', 'charger1', 'combo1') and not preopt, 'Unknown additions')
                report[part] = populate(part, paths[part], originals[part], payloads, work)
                continue
            for name in payloads:
                require(re.fullmatch(r'/[a-zA-Z0-9_./@-]+', name) and '..' not in Path(name).parts
                        and originals[part].get(name, {}).get('kind') == 'file',
                        'Unknown file or outside allowed tree')
            remove = (preopt or {}) if part == 'system' else {}
            for name, expected in remove.items():
                require(name not in payloads and originals[part].get(name, {}).get('sha256') == expected,
                        'Unexpected precompiled file '+name)
            if not payloads:
                require(not remove, 'Removal without a replacement package')
                continue
            installed = replace_files(paths[part], payloads, remove, work)
            report[part] = readback(paths[part], originals[part], payloads, remove,
                                    installed, work/(part+'-after'))
        report['variant'] = audit(*[work/(part+'-after') if changes[part] else work/part
                                    for part in ('system','vendor')])
        parent = json.loads(PARENT.read_bytes())
        label = FILE.replace(VERSION, version)
        print('Writing separate '+suffix+' test image', flush=True)
        report.update(write_image(paths, parent, work, output, label))
        delta = {k for k,h in report['ranges'].items() if source['ranges'][k]!=h}
        require(delta == {k for k,v in changes.items() if v}, 'Unexpected partition change')
        report['passed'] = True
        print('Experiment SHA-256: '+report['sha256'], flush=True)
    finally:
        json_write(output/'image-result.json', report)


def media_inputs(work, system, vendor):
    import check_feedback_media as media
    donor = NATIVE/'frameworks/av/media/libcedarc/library/amm60_64'
    checks = media.check_loaded(system, vendor, False, donor)
    config = work/'media_codecs.xml'
    config.write_bytes(media.configuration())
    ueventd = work/'ueventd.rc'
    original = (vendor/'ueventd.rc').read_bytes()
    checks['mutations_rejected'] = media.negative_tests((vendor/'etc'/media.CHILDREN[1]).read_bytes(),
                                                       original, (system/'ueventd.rc').read_bytes())
    ueventd.write_bytes(original + (media.RULE+'\n').encode())
    plugins = {'/lib64/'+k:donor/k for k in media.PLUGINS}
    return dict(system={'/system'+k:v for k,v in plugins.items()},
                vendor={**plugins, media.CODEC_XML:config, media.UEVENTD:ueventd}), checks


def audit_media(system, vendor):
    from check_feedback_media import check_loaded
    return check_loaded(system, vendor, True)


def main(target):
    pin = os.environ.get('H700_FEEDBACK_SHA256', '')
    check = target.endswith('Verify')
    if target in ('H700FeedbackMedia', 'H700FeedbackMediaVerify'):
        variant(*workspace(), pin, 'media1', media_inputs, audit_media, check)
    elif target in ('H700FeedbackWebView', 'H700FeedbackWebViewVerify'):
        import check_feedback_webview as web
        variant(*workspace(), pin, 'webview1', web.prepare, web.audit, check, WEB_PREOPT)
    elif target in ('H700FeedbackHdmi', 'H700FeedbackHdmiVerify'):
        import check_feedback_hdmi as hdmi
        variant(*workspace(), pin, 'hdmi1', hdmi.prepare, hdmi.audit, check, HDMI_PREOPT)
    elif target in ('H700FeedbackBt', 'H700FeedbackBtVerify'):
        import check_feedback_bt as bt
        variant(*workspace(), pin, 'btplus1', bt.prepare, bt.audit, check, populate=bt.populate)
    elif target in ('H700FeedbackIme', 'H700FeedbackImeVerify'):
        import check_feedback_ime as ime
        from feedback_image import IME_PREOPT
        variant(*workspace(), pin, 'ruime1', ime.prepare, ime.audit, check, IME_PREOPT)
    elif target in ('H700FeedbackCharger', 'H700FeedbackChargerVerify'):
        import check_feedback_charger as charger
        variant(*workspace(), pin, 'charger1', charger.prepare, charger.audit, check, populate=charger.populate)
    else:
        raise ValueError('Unexpected experiment')


if __name__ == '__main__':
    main(sys.argv[1])
