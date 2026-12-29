#!/system/bin/sh
# Stream to a previously identified ROC transport. Never select a device, grant
# access, set a property, restart a service, clear a log or print raw log lines.
set -f
export LC_ALL=C
prop() { /system/bin/getprop "$1" </dev/null 2>/dev/null; }
model=$(prop ro.boot.roc_model)
case "$model" in
    rg28xx|rg34xx|rg34xxsp|rgsp|rg35xxh|rg35xxplus|rg35xx_2025|rg35xxpro|rg35xxsp|rg40xxh|rg40xxv|rgcubexx) ;;
    *) exit 2 ;;
esac
case "$(prop ro.roc.os.version)" in
    0.0.4-feedback-test1-combo1) build=combo1 ;;
    0.0.4-feedback-test1-combo2) build=combo2 ;;
    0.0.5-rc1)
        [ "$(prop ro.build.display.id)" = ROC_OS_ARM64_ver0.0.5-rc1 ] || exit 3
        build=0.0.5-rc1 ;;
    *) exit 3 ;;
esac
[ "$(prop ro.build.product)" = roc_os_source64 ] && [ "$(prop ro.product.device)" = rgsp ] || exit 4
printf 'roc_boot=1\nbuild=%s\nmodel=%s\n' "$build" "$model"
flag() { case "$2" in 0|1) printf '%s=%s\n' "$1" "$2" ;; *) printf '%s=?\n' "$1" ;; esac; }
flag boot_complete "$(prop sys.boot_completed)"
flag clamshell "$(prop ro.boot.roc_clamshell)"
flag configfs "$(prop sys.usb.configfs)"
for key in config state; do
    mode=$(prop "sys.usb.$key")
    case "$mode" in
        mtp|mtp,adb|adb,mtp|adb|none|ptp|ptp,adb|rndis|rndis,adb|midi|midi,adb) ;;
        *) mode='?' ;;
    esac
    printf 'usb_%s=%s\n' "$key" "$mode"
done

# Android 10 UsbDeviceManager.dump and DualDumpOutputStream. A zero mask
# omits the field. Only infer zero from an intact, recognizable handler.
/system/bin/dumpsys -t 4 usb </dev/null 2>/dev/null | /system/bin/awk '
    function bit(k) { return (valid && (k in flags)) ? flags[k] : "?" }
    { sub(/^[[:space:]]+/, ""); sub(/[[:space:]]+$/, "") }
    $0=="device_manager={" { device=1; next }
    device && $0=="handler={" { inside=1; level=1; handlers++; next }
    !inside && $0=="}" { device=0; next }
    !inside { next }
    $0=="}" { if (--level==0) { inside=0; closed++ } next }
    /=[{]$/ { level++; next }
    level!=1 { next }
    /^(current_functions_applied|connected|configured|screen_locked)=(true|false)$/ {
        split($0, pair, "=")
        if (pair[1] in flags) bad=1
        flags[pair[1]]=(pair[2]=="true" ? 1 : 0)
        next
    }
    /^screen_unlocked_functions=/ {
        if (++unlocked>1) bad=1
        if ($0=="screen_unlocked_functions=MTP") mtp=1
        else if ($0 !~ /^screen_unlocked_functions=(ADB|PTP|MIDI|RNDIS|ACCESSORY|AUDIO_SOURCE|NONE)$/) bad=1
    }
    END {
        valid=handlers==1 && closed==1 && !bad && ("current_functions_applied" in flags) &&
              ("screen_locked" in flags) && ("connected" in flags) && ("configured" in flags)
        print "usb_unlocked_mtp=" (valid ? mtp+0 : "?")
        print "usb_applied=" bit("current_functions_applied")
        print "usb_locked=" bit("screen_locked")
        print "usb_connected=" bit("connected")
        print "usb_configured=" bit("configured")
    }
'

/system/bin/cmd package resolve-activity --brief --user 0 -a android.intent.action.MAIN \
    -c android.intent.category.HOME </dev/null 2>/dev/null | /system/bin/awk '
    /^(com[.]overdevs[.]at4k)\/(com[.]overdevs[.]at4k)?[.]MainActivity$/ { at4k++; next }
    /^android\/com[.]android[.]internal[.]app[.]ResolverActivity$/ { picker++; next }
    /^[a-zA-Z0-9_.]+\/[a-zA-Z0-9_.$]+$/ { other++ }
    END {
        print "home=" (at4k+picker+other==1 ? (at4k ? "at4k" : (picker ? "resolver" : "other")) : "?")
    }
'
# The event omits intent categories. Count MAIN resolutions for user 0, never
# assume that an arbitrary chooser means HOME or that an empty log means pass.
/system/bin/logcat -b events -d -t 6000 -v raw 'am_create_activity:V' '*:S' </dev/null 2>/dev/null |
    /system/bin/awk -F, '
    $1=="[0" && $2~/^[0-9]+$/ && $3~/^[0-9]+$/ && $5=="android.intent.action.MAIN" {
        main++
        if ($4=="android/com.android.internal.app.ResolverActivity") picker++
        if ($4~/^com[.]overdevs[.]at4k\/(com[.]overdevs[.]at4k)?[.]MainActivity$/) at4k++
        if ($4~/^com[.]android[.]provision\/(com[.]android[.]provision)?[.]DefaultActivity$/) setup++
    }
    END {
        print "log_setup_main=" (main ? setup+0 : "?")
        print "log_resolver_main=" (main ? picker+0 : "?")
        print "log_at4k_main=" (main ? at4k+0 : "?")
    }
'
/system/bin/logcat -b main -d -t 6000 -v raw 'RocFirstHome:I' 'ROCProvisioning:I' '*:S' </dev/null 2>/dev/null |
    /system/bin/awk '
    /^Factory HOME resolved$/ { resolved=1 }
    /^(Cannot assign factory HOME|Bundled launcher unavailable|Factory HOME pending provisioning)$/ { warning=1 }
    /^Defaults complete$/ { complete=1 }
    END {
        print "log_factory_home=" (warning ? "warning" : (resolved ? "resolved" : "?"))
        print "log_defaults_complete=" (complete ? "seen" : "?")
    }
'
# Do not guess the TF1 slot number from an arbitrary SD card. Read only the
# filesystem actually mounted at /data. Counts exclude filesystem overhead.
/system/bin/cat /proc/mounts </dev/null 2>/dev/null | /system/bin/awk '
    $2=="/data" && $3=="ext4" {
        entries++
        if ($4~/(^|,)rw(,|$)/) rw++
        if ($4~/(^|,)ro(,|$)/) ro++
    }
    END { print "data_ext4=" (entries==1 && rw+ro==1 ? (rw ? "rw" : "ro") : "?") }
'
/system/bin/df -k /data </dev/null 2>/dev/null | /system/bin/awk '
    $NF=="/data" && $2~/^[1-9][0-9]*$/ && length($2)<=11 { total=$2; n++ }
    END { print "data_total_kib=" (n==1 ? total : "?") }
'
