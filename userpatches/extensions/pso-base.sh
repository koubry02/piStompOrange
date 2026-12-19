# piStompOrange: settings for both images. Enabled with ENABLE_EXTENSIONS=pso-base.

# Lock the kernel to the release this project was built and tried with. Armbian otherwise follows the
# moving linux-6.18.y branch, and a new point release can break an Armbian patch (6.18.69 broke
# axp313a-dcdc-ramp-delay). Bump deliberately, like ARMBIAN_REF.
PSO_KERNEL_TAG="v6.18.68"

function mainline_kernel_decide_version__600_pso_lock_kernel() {
	[[ "${KERNEL_MAJOR_MINOR}" == "6.18" ]] || return 0
	declare -g KERNELBRANCH="tag:${PSO_KERNEL_TAG}"
	display_alert "piStompOrange" "kernel locked to ${PSO_KERNEL_TAG}" "info"
}

# U-Boot waits 1 s for a key by default. 0 still lets a key on the serial console stop it
# (Armbian adds CONFIG_ZERO_BOOTDELAY_CHECK), and BOOTDELAY is part of U-Boot's cache key.
function extension_prepare_config__pso_bootdelay() {
	declare -g BOOTDELAY=0
}

# Armbian leaves /home out of the image unless asked: that dropped /home/pistomp (plugins in ~/.lv2,
# pedalboards, user files) from every image up to v0.1.11 / v0.2.11.
function extension_prepare_config__pso_include_home() {
	declare -g INCLUDE_HOME_DIR=yes
}
