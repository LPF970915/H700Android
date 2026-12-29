"""Combine the feedback candidates in a fresh, verified copy of the general image."""
import os
import sys

import check_feedback_bt as bt
import check_feedback_charger as charger
import check_feedback_hdmi as hdmi
import check_feedback_ime as ime
import check_feedback_media as media
import check_feedback_radio as radio
import check_feedback_webview as web
from check_feedback_radio_kernel import RF_RULE
from feedback_additions import populate as add_files
from feedback_experiment import media_inputs, variant
from feedback_image import BUILD_PROP, HDMI_PREOPT, IME_PREOPT, WEB_PREOPT
from feedback_review import require, workspace

REPLACEMENTS = {
    'system': {BUILD_PROP, web.TARGET, hdmi.JAR, '/'+ime.APP, '/'+ime.CHECKSUM,
               *('/system/lib64/'+name for name in media.PLUGINS)},
    'vendor': {bt.CORE, charger.COMMON, hdmi.CONFIG, media.UEVENTD, media.CODEC_XML,
               *('/lib64/'+name for name in media.PLUGINS)},
}
PREOPT = WEB_PREOPT | HDMI_PREOPT | IME_PREOPT


def prepare(work, system, vendor):
    changes = dict(system={}, vendor={})
    checks = {}
    for name, stage in [('media', media_inputs), ('webview', web.prepare), ('hdmi', hdmi.prepare),
                        ('charger', charger.prepare), ('ime', ime.prepare), ('radio', radio.prepare)]:
        print('Preparing '+name, flush=True)
        files, checks[name] = stage(work, system, vendor)
        for part, payloads in files.items():
            require(not (payloads.keys() & changes[part].keys()), 'Conflicting changes: '+name)
            changes[part].update(payloads)
    rules = changes['vendor'][media.UEVENTD]
    require(rules == work/'ueventd.rc' and rules.read_bytes() ==
            (vendor/'ueventd.rc').read_bytes()+(media.RULE+'\n').encode(), 'Unexpected permission edits')
    with rules.open('ab') as f:
        f.write(RF_RULE)
    return changes, checks


def file_meta(part, name):
    if name in charger.PINS[part] or name in charger.DIRS[part]:
        return charger.file_meta(part, name)
    return bt.file_meta(part, name, radio.DIRS)


def check_metadata(image, part):
    charger.check_metadata(image, part)
    bt.check_metadata(image, part, radio.DIRS, radio.PINS)


def populate(part, image, original, payloads, work):
    files = radio.PINS[part] | charger.PINS[part]
    folders = radio.DIRS[part]+charger.DIRS[part]
    require(len(files) == len(radio.PINS[part])+len(charger.PINS[part]) and
            len(set(folders)) == len(folders) and not set(files).intersection(REPLACEMENTS[part]),
            'Overlapping additions')
    return add_files(part, image, original, payloads, work, files=files, folders=folders,
                     replace_vendor=None, file_meta=file_meta, check_metadata=check_metadata,
                     replacements=REPLACEMENTS[part], preopt=PREOPT if part == 'system' else {})


def audit(system, vendor):
    require(all(not (system/n[1:]).exists() for n in PREOPT), 'Stale precompiled code')
    return dict(media=media.check_loaded(system, vendor, True, radio=True),
                webview=web.audit(system, vendor), hdmi=hdmi.audit(system, vendor),
                charger=charger.audit(system, vendor, combo=True), ime=ime.audit(system, vendor),
                radio=radio.audit(system, vendor), obsolete_removed=len(PREOPT))


if __name__ == '__main__':
    target, = sys.argv[1:]
    require(target in ('H700FeedbackCombo', 'H700FeedbackComboVerify'), 'Unexpected target')
    variant(*workspace(), os.environ.get('H700_FEEDBACK_SHA256', ''), 'combo1', prepare, audit,
            target.endswith('Verify'), populate=populate)
