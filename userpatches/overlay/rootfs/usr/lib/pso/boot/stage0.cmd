# piStompOrange boot, stage 0: /boot.scr on the card's first partition (FAT, the only one marked bootable,
# so U-Boot's distro boot runs this and nothing else). Written once with the card image and NEVER updated:
# keep it small. Everything that may need fixing later lives in stage 1 (pso/boot.scr), which updates replace
# safely through the trial below. docs/UPDATES.md explains the whole chain.
#
# Picks the stage-1 script on this partition:
#   1. pso/boot-new.scr while it is on trial (PSO_SCR_TRY > 0; each start uses one try, so a broken new
#      script is given up after two starts);
#   2. pso/boot.scr, the one that worked;
#   3. pso/boot-old.scr, kept by the update while it replaces boot.scr;
#   4. none of them started a system: a plain start of slot A, then slot B.
# A script file that is damaged fails its CRC check and is skipped.
#
# Boot state: U-Boot environment with a CRC, 16 KiB at 12 MiB on the card and a copy at 13 MiB (below the
# first partition, which starts at 16 MiB). The copy is written second, so one of the two is always whole.

setenv pso_vars "PSO_ORDER PSO_A_LEFT PSO_B_LEFT PSO_TRIAL PSO_SCR_TRY"
setexpr pso_scr ${scriptaddr} + 0x100000
setenv pso_st ${ramdisk_addr_r}
${devtype} dev ${devnum}

if ${devtype} read ${pso_st} 0x6000 0x20 && env import -c ${pso_st} 0x4000 ${pso_vars}; then
	echo "pso: boot state read"
elif ${devtype} read ${pso_st} 0x6800 0x20 && env import -c ${pso_st} 0x4000 ${pso_vars}; then
	echo "pso: boot state read from the second copy"
else
	echo "pso: no boot state yet"
fi

setenv pso_stage1 pso/boot.scr
if test -n "${PSO_SCR_TRY}" && test ${PSO_SCR_TRY} -gt 0 && test -e ${devtype} ${devnum}:1 pso/boot-new.scr; then
	setexpr PSO_SCR_TRY ${PSO_SCR_TRY} - 1
	echo "pso: trying the new boot script (${PSO_SCR_TRY} tries left after this one)"
	test -n "${PSO_ORDER}" || setenv PSO_ORDER "A B"
	test -n "${PSO_A_LEFT}" || setenv PSO_A_LEFT 3
	test -n "${PSO_B_LEFT}" || setenv PSO_B_LEFT 3
	test -n "${PSO_TRIAL}" || setenv PSO_TRIAL 0
	env export -c -s 0x4000 ${pso_st} ${pso_vars}
	${devtype} write ${pso_st} 0x6000 0x20
	${devtype} write ${pso_st} 0x6800 0x20
	setenv pso_stage1 pso/boot-new.scr
fi

# Stage 1 starts a system and never comes back; when it does come back, the next one is tried.
for pso_s in ${pso_stage1} pso/boot.scr pso/boot-old.scr; do
	if load ${devtype} ${devnum}:1 ${pso_scr} ${pso_s}; then
		setenv pso_stage1 ${pso_s}
		echo "pso: stage 1 ${pso_s}"
		source ${pso_scr}
		echo "pso: ${pso_s} did not start a system"
	fi
done

echo "pso: no boot script worked; starting slot A or B directly"
for pso_x in A B; do
	if test "${pso_x}" = A; then setenv pso_p 2; else setenv pso_p 3; fi
	if load ${devtype} ${devnum}:${pso_p} ${kernel_addr_r} /boot/Image; then
		part uuid ${devtype} ${devnum}:${pso_p} pso_uuid
		setenv pso_rd -
		if load ${devtype} ${devnum}:${pso_p} ${ramdisk_addr_r} /boot/uInitrd; then setenv pso_rd ${ramdisk_addr_r}; fi
		setenv pso_fdt ${fdtcontroladdr}
		if load ${devtype} ${devnum}:${pso_p} ${fdt_addr_r} /boot/dtb/${fdtfile}; then setenv pso_fdt ${fdt_addr_r}; fi
		setenv bootargs "root=PARTUUID=${pso_uuid} rootwait rootfstype=ext4 console=ttyS0,115200 console=tty1 panic=10 pso.slot=${pso_x} pso.scr=none"
		booti ${kernel_addr_r} ${pso_rd} ${pso_fdt}
	fi
done
echo "pso: nothing to start"
sleep 5
reset
