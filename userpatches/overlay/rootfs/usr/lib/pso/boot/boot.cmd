# piStompOrange boot, stage 1: pso/boot.scr on the card's first partition, run by stage 0 (/boot.scr).
# Picks slot A (partition 2) or B (partition 3) and starts the system in it: kernel, initrd, device tree and
# overlays all come from that slot's /boot, with its own armbianEnv.txt, so a full update changes them together.
# Updatable: an update writes a newer one as pso/boot-new.scr and stage 0 gives it two starts before going
# back to this one. Bump pso_boot_version with every change: the pedal never replaces a newer one with an
# older one. docs/UPDATES.md explains the chain; scripts/ab-test/test_boot.py runs it in U-Boot under qemu.
#
# Boot state (read by stage 0, written here once per start):
#   PSO_ORDER    the slots in the order to try them, "A B" or "B A"
#   PSO_A_LEFT   starts slot A still gets before it is given up (each start takes one; the pedal gives three
#   PSO_B_LEFT   back once it has started properly)
#   PSO_TRIAL    the slot an update just wrote ("0" for none): the pedal checks it harder before keeping it
#   PSO_SCR_TRY  starts left for pso/boot-new.scr (stage 0)
# When no slot in PSO_ORDER has a start left, both get three again (better than a pedal that never starts).

setenv pso_boot_version 1
setenv pso_vars "PSO_ORDER PSO_A_LEFT PSO_B_LEFT PSO_TRIAL PSO_SCR_TRY"
test -n "${pso_st}" || setenv pso_st ${ramdisk_addr_r}
test -n "${PSO_ORDER}" || setenv PSO_ORDER "A B"
test -n "${PSO_A_LEFT}" || setenv PSO_A_LEFT 3
test -n "${PSO_B_LEFT}" || setenv PSO_B_LEFT 3
test -n "${PSO_TRIAL}" || setenv PSO_TRIAL 0
test -n "${PSO_SCR_TRY}" || setenv PSO_SCR_TRY 0

# No start left anywhere: three each again, and both slots back in the order.
setenv pso_any
setenv pso_has_a
setenv pso_has_b
for pso_s in ${PSO_ORDER}; do
	if test "${pso_s}" = A; then
		setenv pso_has_a 1
		if test ${PSO_A_LEFT} -gt 0; then setenv pso_any 1; fi
	fi
	if test "${pso_s}" = B; then
		setenv pso_has_b 1
		if test ${PSO_B_LEFT} -gt 0; then setenv pso_any 1; fi
	fi
done
if test -z "${pso_any}"; then
	echo "pso: no slot has a start left; three each again"
	setenv PSO_A_LEFT 3
	setenv PSO_B_LEFT 3
	test -n "${pso_has_a}" || setenv PSO_ORDER "${PSO_ORDER} A"
	test -n "${pso_has_b}" || setenv PSO_ORDER "${PSO_ORDER} B"
fi

# The first slot in the order with a start left and a kernel in it. The start is counted before anything
# else, so a slot without a system costs its tries and is passed over.
setenv pso_slot
for pso_s in ${PSO_ORDER}; do
	if test -z "${pso_slot}"; then
		if test "${pso_s}" = A; then
			setenv pso_part 2
			setenv pso_left ${PSO_A_LEFT}
		else
			setenv pso_part 3
			setenv pso_left ${PSO_B_LEFT}
		fi
		if test ${pso_left} -gt 0; then
			setexpr pso_left ${pso_left} - 1
			if test "${pso_s}" = A; then setenv PSO_A_LEFT ${pso_left}; else setenv PSO_B_LEFT ${pso_left}; fi
			if test -e ${devtype} ${devnum}:${pso_part} /boot/Image; then
				setenv pso_slot ${pso_s}
				echo "pso: starting slot ${pso_s} (${pso_left} more starts before it is given up)"
			else
				echo "pso: slot ${pso_s} has no system"
			fi
		fi
	fi
done

env export -c -s 0x4000 ${pso_st} ${pso_vars}
${devtype} write ${pso_st} 0x6000 0x20
${devtype} write ${pso_st} 0x6800 0x20

if test -z "${pso_slot}"; then
	echo "pso: no slot could be started"
	sleep 3
	reset
fi

# ---- From here on, Armbian's boot script (boot-sun50i-next.cmd), reading from the slot.
setenv load_addr "0x45000000"
setenv overlay_error "false"
setenv verbosity "1"
setenv rootfstype "ext4"
setenv console "both"
setenv docker_optimizations "on"
setenv bootlogo "false"
setenv vendor "allwinner"
setenv pso_prefix /boot/

if setexpr subfdt sub ${vendor}/ "" ${fdtfile}; then setenv deffdt_file ${subfdt}; fi
setenv deffdt_dir "${pso_prefix}dtb"
setenv fdtdir "${deffdt_dir}/${vendor}"

if test -e ${devtype} ${devnum}:${pso_part} ${pso_prefix}armbianEnv.txt; then
	load ${devtype} ${devnum}:${pso_part} ${load_addr} ${pso_prefix}armbianEnv.txt
	env import -t ${load_addr} ${filesize}
fi
if setexpr subfdt sub ${vendor}/ "" ${fdtfile}; then setenv fdtfile ${subfdt}; fi

if test -e ${devtype} ${devnum}:${pso_part} "${fdtdir}/${fdtfile}"; then
	echo "Load fdt: ${fdtdir}/${fdtfile}"
elif test -e ${devtype} ${devnum}:${pso_part} "${deffdt_dir}/${fdtfile}"; then
	setenv fdtdir "${deffdt_dir}"
elif test -e ${devtype} ${devnum}:${pso_part} "${deffdt_dir}/${vendor}/${deffdt_file}"; then
	setenv fdtdir "${deffdt_dir}/${vendor}"
	setenv fdtfile "${deffdt_file}"
elif test -e ${devtype} ${devnum}:${pso_part} "${deffdt_dir}/${deffdt_file}"; then
	setenv fdtdir "${deffdt_dir}"
	setenv fdtfile "${deffdt_file}"
fi

if test "${console}" = "display" || test "${console}" = "both"; then setenv consoleargs "console=ttyS0,115200 console=tty1"; fi
if test "${console}" = "serial"; then setenv consoleargs "console=ttyS0,115200"; fi
if test "${bootlogo}" = "true"; then
	setenv consoleargs "splash plymouth.ignore-serial-consoles ${consoleargs}"
else
	setenv consoleargs "splash=verbose ${consoleargs}"
fi

part uuid ${devtype} ${devnum}:1 partuuid
part uuid ${devtype} ${devnum}:${pso_part} pso_rootuuid

# The slot's root by its partition, never armbianEnv's rootdev (both slots may hold the same file system).
# panic=10: a kernel that dies restarts, so a broken slot uses up its starts instead of hanging.
setenv bootargs "root=PARTUUID=${pso_rootuuid} rootwait rootfstype=${rootfstype} ${consoleargs} consoleblank=0 loglevel=${verbosity} ubootpart=${partuuid} usb-storage.quirks=${usbstoragequirks} panic=10 pso.slot=${pso_slot} pso.scr=${pso_stage1} pso.boot=${pso_boot_version} ${extraargs} ${extraboardargs}"
if test "${docker_optimizations}" = "on"; then setenv bootargs "${bootargs} cgroup_enable=memory"; fi

setenv pso_fdt ${fdtcontroladdr}
if load ${devtype} ${devnum}:${pso_part} ${fdt_addr_r} ${fdtdir}/${fdtfile}; then
	setenv pso_fdt ${fdt_addr_r}
	fdt addr ${fdt_addr_r}
	fdt resize 65536
	for overlay_file in ${overlays}; do
		setenv overlay_found "false"
		for overlay_prefix_item in ${overlay_prefix}; do
			if test "${overlay_found}" = "false" && test -e ${devtype} ${devnum}:${pso_part} ${fdtdir}/overlay/${overlay_prefix_item}-${overlay_file}.dtbo && load ${devtype} ${devnum}:${pso_part} ${load_addr} ${fdtdir}/overlay/${overlay_prefix_item}-${overlay_file}.dtbo; then
				setenv overlay_found "true"
				echo "Applying kernel provided DT overlay ${overlay_prefix_item}-${overlay_file}.dtbo"
				fdt apply ${load_addr} || setenv overlay_error "true"
			fi
		done
		if test "${overlay_found}" = "false" && test -e ${devtype} ${devnum}:${pso_part} ${fdtdir}/overlay/${overlay_file}.dtbo && load ${devtype} ${devnum}:${pso_part} ${load_addr} ${fdtdir}/overlay/${overlay_file}.dtbo; then
			echo "Applying kernel provided DT overlay ${overlay_file}.dtbo"
			fdt apply ${load_addr} || setenv overlay_error "true"
		fi
	done
	for overlay_file in ${user_overlays}; do
		if load ${devtype} ${devnum}:${pso_part} ${load_addr} ${pso_prefix}overlay-user/${overlay_file}.dtbo; then
			echo "Applying user provided DT overlay ${overlay_file}.dtbo"
			fdt apply ${load_addr} || setenv overlay_error "true"
		fi
	done
	if test "${overlay_error}" = "true"; then
		echo "Error applying DT overlays, restoring original DT"
		load ${devtype} ${devnum}:${pso_part} ${fdt_addr_r} ${fdtdir}/${fdtfile}
	else
		for overlay_prefix_item in ${overlay_prefix}; do
			if test -e ${devtype} ${devnum}:${pso_part} ${fdtdir}/overlay/${overlay_prefix_item}-fixup.scr && load ${devtype} ${devnum}:${pso_part} ${load_addr} ${fdtdir}/overlay/${overlay_prefix_item}-fixup.scr; then
				echo "Applying kernel provided DT fixup script (${overlay_prefix_item}-fixup.scr)"
				source ${load_addr}
			fi
		done
		if test -e ${devtype} ${devnum}:${pso_part} ${pso_prefix}fixup.scr; then
			load ${devtype} ${devnum}:${pso_part} ${load_addr} ${pso_prefix}fixup.scr
			echo "Applying user provided fixup script (fixup.scr)"
			source ${load_addr}
		fi
	fi
fi

setenv pso_rd -
if load ${devtype} ${devnum}:${pso_part} ${ramdisk_addr_r} ${pso_prefix}uInitrd; then setenv pso_rd ${ramdisk_addr_r}; fi
if load ${devtype} ${devnum}:${pso_part} ${kernel_addr_r} ${pso_prefix}Image; then
	booti ${kernel_addr_r} ${pso_rd} ${pso_fdt}
fi

echo "pso: slot ${pso_slot} did not start"
sleep 3
reset
