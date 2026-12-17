# piStompOrange: fully preemptible (PREEMPT_RT) kernel for the v0.2 "rt" image.
# Enabled with ENABLE_EXTENSIONS=pso-rt. The v0.1 "stable" image leaves the kernel alone.

function custom_kernel_config__pso_preempt_rt() {
	kernel_config_modifying_hashes+=("pso-rt-v1")
	if [[ -f .config ]]; then
		display_alert "piStompOrange" "PREEMPT_RT, 1000 Hz tick" "info"
		kernel_config_force_n PREEMPT_NONE PREEMPT_VOLUNTARY PREEMPT PREEMPT_LAZY PREEMPT_DYNAMIC HZ_100 HZ_250 HZ_300
		opts_y+=("EXPERT" "PREEMPT_RT" "HZ_1000")
		opts_val["HZ"]="1000"
	fi
}
