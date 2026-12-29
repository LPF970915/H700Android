#!/system/bin/sh
# Run only in an existing, authorized Android shell on the identified ROC device.
# No privileged access, writes, ADB selection, persistent services or log dumps.
set -f
export LC_ALL=C

property() {
    /system/bin/getprop "$1" </dev/null 2>/dev/null
}

model=$(property ro.boot.roc_model)
case "$model" in
    rg28xx|rg34xx|rg34xxsp|rgsp|rg35xxh|rg35xxplus|rg35xx_2025|rg35xxpro|rg35xxsp|rg40xxh|rg40xxv|rgcubexx) ;;
    *) printf '%s\n' 'ROC model unavailable or unsupported' >&2; exit 2 ;;
esac
printf 'roc_display=1\nmodel=%s\n' "$model"

# Print only bounded numbers and known enums. A missing value is not zero.
number() {
    case "$1" in ''|*[!0-9]*|??????*) return 1 ;; esac
    printf '%s' "$1"
}

pair() {
    a=$(number "$1") && b=$(number "$2") && printf '%sx%s' "$a" "$b"
}

dimension() {
    case "$1" in *x*) pair "${1%%x*}" "${1#*x}" ;; *) return 1 ;; esac
}

emit() {
    printf '%s=%s\n' "$1" "${2:-?}"
}

route=$(property ro.boot.roc_route)
case "$route" in selector|start_once|start_saved) ;; *) route= ;; esac
emit route "$route"
emit profile "$(number "$(property ro.boot.roc_panel_profile)")"
emit boot_native "$(pair "$(property ro.boot.roc_native_width)" "$(property ro.boot.roc_native_height)")"
emit boot_logical "$(pair "$(property ro.boot.roc_logical_width)" "$(property ro.boot.roc_logical_height)")"
emit boot_rotation "$(number "$(property ro.boot.roc_rotation)")"
orientation=$(property ro.surface_flinger.primary_display_orientation)
case "$orientation" in ORIENTATION_0|ORIENTATION_90|ORIENTATION_180|ORIENTATION_270) ;; *) orientation= ;; esac
emit sf_property "$orientation"

fb=/sys/class/graphics/fb0
field() {
    line=
    IFS= read -r line 2>/dev/null < "$fb/$1" || [ -n "$line" ] || return 1
    printf '%s' "$line"
}

comma() {
    case "$1" in *,*) pair "${1%%,*}" "${1#*,}" ;; *) return 1 ;; esac
}
emit fb_virtual "$(comma "$(field virtual_size)")"
emit fb_bpp "$(number "$(field bits_per_pixel)")"
emit fb_stride_bytes "$(number "$(field stride)")"
offsets=$(comma "$(field pan)")
if [ -n "$offsets" ]; then
    offsets="${offsets%x*},${offsets#*x}"
fi
emit fb_xyoffset "$offsets"
mode=$(field mode)
case "$mode" in
    [UDVS]:*x*[pid]-*) mode=${mode#?:}; mode=$(dimension "${mode%[pid]-*}") ;;
    *) mode= ;;
esac
emit fb_mode "$mode"

# The optional Allwinner report contains internal addresses. Extract only the
# padded width and height of screen 0's LCD line. Do not print raw lines.
lcd_size() {
    active=no
    tab=$(printf '\t')
    while IFS= read -r row; do
        case "$row" in
            'screen 0:') active=yes ;;
            'screen '*) active=no ;;
            "${tab}lcd output${tab}"*)
                [ "$active" = yes ] || continue
                # The kernel pads these as %4ux%4u. Globbing is disabled.
                set -- ${row##*"$tab"}
                case $# in
                    1) dimension "$1" ;;
                    2) case "$1" in *x) dimension "$1$2" ;; esac ;;
                esac
                return
                ;;
        esac
    done
}
disp=/sys/class/disp/disp/attr/sys
lcd=
if [ -r "$disp" ]; then
    lcd=$(lcd_size 2>/dev/null < "$disp")
fi
emit lcd_screen0 "$lcd"

# WindowManager reports its own initial and forced sizes, not LCD scanout.
wm_sizes() {
    physical=
    override=
    while IFS= read -r row; do
        case "$row" in
            'Physical size: '*) physical=$(dimension "${row#Physical size: }") ;;
            'Override size: '*) override=$(dimension "${row#Override size: }") ;;
        esac
    done
    emit wm_initial "$physical"
    emit wm_override "$override"
}
/system/bin/wm size </dev/null 2>/dev/null | wm_sizes
