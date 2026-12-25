#!/bin/bash
# Builds what scripts/ab-test/test_boot.py needs to run the card's boot scripts in real U-Boot under qemu:
#   - U-Boot at the version Armbian puts on the pedal (sunxi64's BOOTBRANCH), for qemu's arm64 machine, with the
#     pedal's distro boot (config_distro_bootcmd.h, partitions marked bootable only) and its old hush parser;
#   - an arm64 kernel and a static busybox (Ubuntu's) for the little test systems in the slots.
# Needs: git, make, gcc, gcc-aarch64-linux-gnu, bison, flex, libssl-dev, libgnutls28-dev, uuid-dev, curl, dpkg-deb.
#   scripts/ab-test/setup.sh [DIR]      (default ~/.cache/pso-ab-test; prints the variables to export)
set -euo pipefail
dir=${1:-${XDG_CACHE_HOME:-$HOME/.cache}/pso-ab-test}
UBOOT_TAG=${UBOOT_TAG:-v2026.10}
mkdir -p "$dir"
cd "$dir"
exec 3>&1 1>&2          # everything but the last line goes to stderr: the caller evals stdout

if [[ ! -s ub-qemu/u-boot.bin ]]; then
	[[ -d u-boot ]] || git clone -q --depth 1 --branch "$UBOOT_TAG" https://github.com/u-boot/u-boot.git u-boot
	cat > u-boot/include/configs/qemu-arm.h <<-'EOF'
		/* piStompOrange test build: the pedal's distro boot (config_distro_bootcmd.h) on virtio. */
		#ifndef __CONFIG_H
		#define __CONFIG_H
		#define CFG_SYS_SDRAM_BASE		0x40000000
		#define BOOT_TARGET_DEVICES(func) func(VIRTIO, virtio, 0)
		#include <config_distro_bootcmd.h>
		#define CFG_EXTRA_ENV_SETTINGS BOOTENV "fdtfile=qemu.dtb\0"
		#endif
	EOF
	sed -i 's/^boot_targets=.*/boot_targets=virtio0/' u-boot/board/emulation/qemu-arm/qemu-arm.env
	make -s -C u-boot O="$dir/ub-qemu" CROSS_COMPILE=aarch64-linux-gnu- qemu_arm64_defconfig
	u-boot/scripts/config --file ub-qemu/.config --disable BOOTSTD_FULL --disable BOOTSTD_DEFAULTS \
		--enable DISTRO_DEFAULTS --set-str BOOTCOMMAND "run distro_bootcmd" --enable USE_BOOTCOMMAND \
		--disable HUSH_MODERN_PARSER --enable HUSH_OLD_PARSER --enable LEGACY_IMAGE_FORMAT \
		--enable CMD_IMPORTENV --enable CMD_EXPORTENV --enable CMD_SETEXPR --enable CMD_EXT4 --enable CMD_FAT \
		--enable FAT_WRITE --enable CMD_PART --enable CMD_ITEST --enable PARTITION_UUIDS --set-val BOOTDELAY 0
	make -s -C ub-qemu CROSS_COMPILE=aarch64-linux-gnu- olddefconfig
	make -s -C ub-qemu -j"$(nproc)" CROSS_COMPILE=aarch64-linux-gnu- >/dev/null
fi

if [[ ! -s Image || ! -x busybox ]]; then
	mirror=http://ports.ubuntu.com/ubuntu-ports
	curl -fsSL "$mirror/dists/noble/main/binary-arm64/Packages.gz" | zcat > Packages
	pick() { awk -v p="$1" '$1 == "Package:" {ok = ($2 ~ p)} ok && $1 == "Filename:" {print $2}' Packages | sort -V | tail -1; }
	k=$(pick '^linux-image-[0-9.-]+-generic$')
	b=$(pick '^busybox-static$')
	curl -fsSL -o k.deb "$mirror/$k"
	curl -fsSL -o b.deb "$mirror/$b"
	rm -rf kx bx && mkdir kx bx && dpkg-deb -x k.deb kx && dpkg-deb -x b.deb bx
	zcat kx/boot/vmlinuz-* > Image
	install -m 755 "$(find bx -name busybox -type f | head -1)" busybox
	rm -rf kx bx k.deb b.deb Packages
fi

echo >&3 "export PSO_UBOOT=$dir/ub-qemu/u-boot.bin PSO_TEST_KERNEL=$dir/Image PSO_TEST_BUSYBOX=$dir/busybox"
