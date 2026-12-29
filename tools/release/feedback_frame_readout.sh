#!/system/bin/sh
# Read after playback in ROC Offline Check. Never clear SurfaceFlinger history.
# Output includes neither other layer names nor device or account identifiers.
set -f
export LC_ALL=C
prop() { /system/bin/getprop "$1" </dev/null 2>/dev/null; }
model=$(prop ro.boot.roc_model)
case "$model" in
    rg28xx|rg34xx|rg34xxsp|rgsp|rg35xxh|rg35xxplus|rg35xx_2025|rg35xxpro|rg35xxsp|rg40xxh|rg40xxv|rgcubexx) ;;
    *) printf '%s\n' 'ROC model unavailable or unsupported' >&2; exit 2 ;;
esac
printf 'roc_frames=1\nmodel=%s\n' "$model"
flag() {
    case "$(prop "$1")" in
        1|true) echo 1 ;;
        0|false) echo 0 ;;
        *) echo '?' ;;
    esac
}
printf 'software_vsync=%s\ndisable_backpressure=%s\n' \
    "$(flag persist.vendor.hwc.software_vsync)" "$(flag debug.sf.disable_backpressure)"
sf() { /system/bin/dumpsys -t 4 SurfaceFlinger "$@" </dev/null 2>/dev/null; }
layer=$(sf --list | /system/bin/awk '
    /^SurfaceView - com[.]roc[.]offlinecheck\/com[.]roc[.]offlinecheck[.]CheckActivity#[0-9]+$/ &&
        length($0) < 96 { name=$0; count++ }
    END { if (count == 1) print name }
')
if [ -z "$layer" ]; then
    echo 'sample=unavailable'
    exit 0
fi
# Android 10 FrameTracker columns are desired, actual present, frame ready.
# Allow empty slots and pending fences. Never sort or interpolate timestamps.
sf --latency "$layer" | /system/bin/awk '
    NR == 1 {
        if (!NF) next
        if (NF != 1 || $1 !~ /^[0-9]+$/ || $1 < 4000000 || $1 > 100000000) bad=1
        period=$1+0
        next
    }
    NF == 0 { next }
    {
        if (!period || NR > 129 || NF != 3) { bad=1; next }
        for (i=1; i<=3; i++) {
            if (length($i)>19 || $i !~ /^[0-9]+$/) bad=1
        }
        if (bad || $2 ~ /^0+$/) next
        if ($2 ~ /^9223372036854775807$/) { pending++; next }
        if ($2+0 > 9007199254740991) { bad=1; next }
        value=$2+0
        if (count) {
            gap=value-last
            if (gap <= 0) { bad=1; next }
            if (gap > longest) longest=gap
            if (gap > 2.5*period) wide++
        } else first=value
        count++
        last=value
    }
    END {
        if (bad) { print "sample=invalid"; exit }
        if (!period) { print "sample=unavailable"; exit }
        printf "sample=%s\n", (count>=2 ? "measured" : "insufficient")
        printf "period_ns=%.0f\npresented=%d\npending=%d\n",period,count,pending
        if (count>=2)
            printf "span_ns=%.0f\nmax_gap_ns=%.0f\ngaps_over_2_5_periods=%d\n",last-first,longest,wide
    }
'
