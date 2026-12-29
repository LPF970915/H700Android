#!/bin/sh
# Before any TF1 partition is mounted. Never formats or migrates a card.
set -efu
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
disk=${1:?TF1 device required}
data=${disk}p7
helper=/grow/roc-grow-userdata-gpt

reject() {
    echo "ROC_GROW_REJECTED: $*" >&2
    exit 1
}

# e2fsprogs 1.44.4 adjust_fs_info() drops an incomplete last group if
# the bitmaps, inode table, optional backups and 50 free blocks do not fit.
# Compute the only other acceptable block count *before* resize2fs consumes
# reserved GDT blocks. Unknown geometry retains the exact-size requirement.
volume_goal() {
    goal=$target
    tail=$((target % 32768))
    [ "$tail" -gt 0 ] || return 0
    # 47 little-endian words at superblock offsets 20..207, H700 arm64.
    words=$(od -An -v -t u4 -j 1044 -N 188 "$data") || return 0
    set -- $words
    [ "$#" -eq 47 ] || return 0
    # first_data_block, log_block/cluster_size, blocks/clusters/inodes per group
    [ "$1 $2 $3 $4 $5 $6" = "0 2 2 32768 32768 8192" ] || return 0
    inode_size=$((${18} & 65535))
    compat=${19} incompat=${20} ro_compat=${21}
    reserved=$((${47} >> 16))
    # No sparse_super2, meta_bg, 64bit descriptors or bigalloc.
    [ "$inode_size" -eq 256 ] && [ "$reserved" -le 1024 ] &&
        [ $((compat & 512 | incompat & 144 | ro_compat & 512)) -eq 0 ] || return 0
    group=$((target / 32768))
    [ "$group" -gt 0 ] || return 0
    minimum=$((2 + 8192 * inode_size / 4096 + 50))
    # With sparse_super only group 1 and powers of 3, 5 or 7 have backups.
    backup=0
    if [ $((ro_compat & 1)) -eq 0 ]; then
        backup=1
    else
        for base in 3 5 7; do
            n=$group
            while [ $((n % base)) -eq 0 ]; do n=$((n / base)); done
            if [ "$n" -eq 1 ]; then backup=1; break; fi
        done
    fi
    if [ "$backup" -eq 1 ]; then
        minimum=$((minimum + 1 + group / 128 + 1 + reserved))
    fi
    if [ "$tail" -lt "$minimum" ]; then goal=$((target - tail)); fi
}

read_volume() {
    rc=0
    info=$("$helper" --check-volume "$data") || rc=$?
    echo "$info"
    case "$rc" in 0|4) ;; *) exit "$rc" ;; esac
    blocks=${info#ROC_EXT4_BLOCKS=}
    blocks=${blocks%% *}
    case "$blocks" in ''|0*|*[!0-9]*) reject "invalid filesystem size" ;; esac
    [ "$info" = "ROC_EXT4_BLOCKS=$blocks TARGET=$target" ] || reject "wrong filesystem target"
    [ "$blocks" -le "$target" ] || reject "filesystem larger than partition"
}

rc=0
layout=$("$helper" --check "$disk") || rc=$?
case "$rc" in
    0) ;;
    4)
        rc=0
        "$helper" --apply "$disk" || rc=$?
        case "$rc" in
            0) layout=$("$helper" --check "$disk") || reject "GPT readback" ;;
            4) sync; reboot -f; exit 1 ;;
            *) exit "$rc" ;;
        esac
        ;;
    *) exit "$rc" ;;
esac
sectors=${layout#ROC_USERDATA_TARGET_SECTORS=}
case "$sectors" in ''|0*|*[!0-9]*) reject "invalid GPT target" ;; esac
echo "$layout"
# BLKRRPART can return before devtmpfs exposes the replacement partitions.
# Never resize against the old kernel extent or mount a half-refreshed card.
tries=0
while :; do
    seen=
    if [ -b "${disk}p5" ] && [ -b "${disk}p6" ] && [ -b "$data" ] &&
        read -r seen 2>/dev/null < "/sys/class/block/${data##*/}/size" &&
        [ "$seen" = "$sectors" ]; then break; fi
    [ "$tries" -lt 30 ] || reject "TF1 partition refresh timed out"
    tries=$((tries + 1))
    sleep 1
done
target=$((sectors / 8))
read_volume
[ "$blocks" != "$target" ] || exit 0
volume_goal
if [ "$blocks" = "$goal" ]; then
    echo "ROC_EXT4_UNUSED_TAIL=$tail"
    exit 0
fi
[ "$blocks" -lt "$goal" ] || reject "unexpected partial group"
echo "ROC_EXT4_GROW_TARGET=$goal"
rc=0
/grow/e2fsck_static -f -p "$data" || rc=$?
case "$rc" in 0|1) ;; *) exit "$rc" ;; esac
/grow/roc-resize2fs-static "$data"
read_volume
[ "$blocks" = "$target" ] || [ "$blocks" = "$goal" ] || reject "incomplete filesystem growth"
sync
