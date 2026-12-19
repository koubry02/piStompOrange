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
