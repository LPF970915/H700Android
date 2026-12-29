#!/system/bin/sh
# Passive status only. The host must first identify a single authorized H700 transport.
# Do not print the BT address, controller name, bond list, device IDs or raw dumps.
export LC_ALL=C
prop() { /system/bin/getprop "$1" </dev/null 2>/dev/null; }
model=$(prop ro.boot.roc_model)
case "$model" in
    rg35xxplus|rg35xxh|rg35xxsp|rg35xxpro|rg40xxh|rg40xxv|rg34xx|rg34xxsp|rgcubexx|rgsp) expected=1 ;;
    rg28xx|rg35xx_2025) expected=0 ;;
    *) exit 2 ;;
esac
case "$(prop ro.roc.os.version)" in
    0.0.4-feedback-test1-combo1|0.0.4-feedback-test1-combo2) ;;
    0.0.5-rc1) [ "$(prop ro.build.display.id)" = ROC_OS_ARM64_ver0.0.5-rc1 ] || exit 3 ;;
    *) exit 3 ;;
esac
# The generic product label is shared by every selector SKU.
[ "$(prop ro.build.product)" = roc_os_source64 ] || exit 4
[ "$(prop ro.product.device)" = rgsp ] || exit 4
printf 'roc_radio=1\nmodel=%s\nexpected=%s\n' "$model" "$expected"
flag() { case "$2" in 0|1) printf '%s=%s\n' "$1" "$2" ;; *) printf '%s=?\n' "$1" ;; esac; }
flag boot_complete "$(prop sys.boot_completed)"
flag clamshell "$(prop ro.boot.roc_clamshell)"
case "$(prop ro.boot.product.hardware.sku)" in
    roc_rtl8821cs) echo sku=1 ;;
    '') echo sku=0 ;;
    *) echo sku=? ;;
esac
case "$(prop init.svc.vendor.bluetooth-1-0)" in
    running) echo hal=running ;;
    stopped) echo hal=stopped ;;
    restarting) echo hal=restarting ;;
    *) echo hal=? ;;
esac
# On a user build shell may not read init.svc.*. Process visibility is
# separate evidence. It does not establish the init state or HCI readiness.
hal_count=$(/system/bin/ps -A -o ARGS </dev/null 2>/dev/null |
    /system/bin/grep -Ec '^(/vendor/bin/hw/)?android[.]hardware[.]bluetooth@1[.]0-service([[:space:]]|$)')
case "$hal_count" in
    1) echo hal_process=observed ;;
    ''|0) echo hal_process=? ;;
    *) echo hal_process=multiple ;;
esac
features=$(/system/bin/cmd package list features </dev/null 2>/dev/null)
for f in bluetooth bluetooth_le; do
    case "$features" in
        *feature:*) if printf '%s\n' "$features" | /system/bin/grep -qx "feature:android[.]hardware[.]$f"; then
                        flag "$f" 1
                    else flag "$f" 0; fi ;;
        *) flag "$f" '?' ;;
    esac
done
total=0
state='?'
for node in /sys/class/rfkill/rfkill*; do
    [ -d "$node" ] || continue
    [ "$(/system/bin/cat "$node/type" 2>/dev/null)" = bluetooth ] || continue
    [ "$(/system/bin/cat "$node/name" 2>/dev/null)" = sunxi-bt ] || continue
    total=$((total + 1))
    state=$(/system/bin/cat "$node/state" 2>/dev/null)
done
case "$total" in
    1) echo sunxi_bt=unique ;;
    0) echo sunxi_bt=unobserved ;;
    *) echo sunxi_bt=multiple; state='?' ;;
esac
flag rfkill_state "$state"
# Filter on device. Do not expose the dump to the host.
manager=$(/system/bin/dumpsys -t 5 bluetooth_manager </dev/null 2>/dev/null |
    /system/bin/grep -E '^[[:space:]]*(state: (ON|OFF|TURNING_ON|TURNING_OFF|BLE_ON|BLE_TURNING_ON|BLE_TURNING_OFF)|Profile: (A2dpService|HidHostService|GattService))[[:space:]]*$')
status=$(printf '%s\n' "$manager" | /system/bin/grep -E '^[[:space:]]*state:' | /system/bin/head -n 1)
case "$status" in
    *'state: ON') echo adapter=ON ;;
    *'state: OFF') echo adapter=OFF ;;
    *'state: BLE_ON') echo adapter=BLE_ON ;;
    *'state: BLE_TURNING_ON') echo adapter=BLE_TURNING_ON ;;
    *'state: BLE_TURNING_OFF') echo adapter=BLE_TURNING_OFF ;;
    *'state: TURNING_ON') echo adapter=TURNING_ON ;;
    *'state: TURNING_OFF') echo adapter=TURNING_OFF ;;
    *) echo adapter=? ;;
esac
for profile in A2dpService HidHostService GattService; do
    case "$manager" in
        *"Profile: $profile"*) printf '%s=observed\n' "$profile" ;;
        *) printf '%s=?\n' "$profile" ;;
    esac
done
exit 0
