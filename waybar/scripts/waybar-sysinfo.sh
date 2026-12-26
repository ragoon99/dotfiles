#!/usr/bin/env bash
# waybar-sysinfo.sh — custom Waybar module
# Outputs JSON with: per-core CPU usage, RAM usage, CPU temperature, network speeds
# Usage in waybar config: "exec": "/path/to/waybar-sysinfo.sh"
#                         "interval": 2
# Dependencies: bash, awk, coreutils, lm_sensors (for temp), iproute2, jq

# ── helpers ─────────────────────────────────────────────────────────────────

# Read /proc/stat twice to compute real delta-based CPU usage.
# Returns space-separated per-core percentages (core0 core1 … coreN).
get_cpu_usage() {
	local delay=0.5

	# First sample
	mapfile -t lines1 < <(grep '^cpu[0-9]' /proc/stat)
	sleep "$delay"
	# Second sample
	mapfile -t lines2 < <(grep '^cpu[0-9]' /proc/stat)

	local result=()
	for i in "${!lines1[@]}"; do
		read -r _ u1 n1 s1 id1 io1 irq1 sirq1 _ <<<"${lines1[$i]}"
		read -r _ u2 n2 s2 id2 io2 irq2 sirq2 _ <<<"${lines2[$i]}"

		local idle1=$((id1 + io1))
		local idle2=$((id2 + io2))
		local total1=$((u1 + n1 + s1 + id1 + io1 + irq1 + sirq1))
		local total2=$((u2 + n2 + s2 + id2 + io2 + irq2 + sirq2))

		local dtotal=$((total2 - total1))
		local didle=$((idle2 - idle1))

		if ((dtotal == 0)); then
			result+=("0")
		else
			local pct=$(((dtotal - didle) * 100 / dtotal))
			result+=("$pct")
		fi
	done

	echo "${result[@]}"
}

# Returns used/total RAM in GiB as "used total"
get_ram() {
	awk '/^MemTotal/{total=$2} /^MemAvailable/{avail=$2}
         END {
             used  = (total - avail) / 1024 / 1024
             total = total / 1024 / 1024
             printf "%.1f %.1f", used, total
         }' /proc/meminfo
}

# Returns CPU temperature in °C (integer).
# Tries lm_sensors → /sys/class/thermal → fallback "N/A"
get_temp() {
	if command -v sensors &>/dev/null; then
		local t
		t=$(sensors 2>/dev/null |
			awk '/^(Tctl|Tdie|Core 0|Package id 0|CPU Temperature|temp1|k10temp)/ {
                       match($0, /[+-]([0-9]+(\.[0-9]*)?)°C/, arr)
                       if (arr[1] != "") { print int(arr[1]); exit }
                   }')
		[[ -n "$t" ]] && {
			echo "$t"
			return
		}
	fi

	for zone in /sys/class/thermal/thermal_zone*/temp; do
		[[ -f "$zone" ]] || continue
		local raw
		raw=$(cat "$zone" 2>/dev/null)
		local celsius=$((raw / 1000))
		if ((celsius > 0 && celsius < 120)); then
			echo "$celsius"
			return
		fi
	done

	echo "N/A"
}

# Interface carrying the preferred default route (empty when offline)
default_iface() {
	ip -j route show default 2>/dev/null |
		jq -r 'sort_by(.metric // 0)[0].dev // empty'
}

# Formats a KiB/s value compactly (0K, 1.2M, 117M). Padded on the right to 4
# characters so the bar doesn't shift and the number stays next to its icon.
format_speed() {
	awk -v k="$1" 'BEGIN {
		m = k / 1024
		if (k < 1000)      s = k "K"
		else if (m < 9.95) s = sprintf("%.1fM", m)
		else               s = sprintf("%.0fM", m)
		printf "%-4s", s
	}'
}

# Returns network speeds in KiB/s
get_net_speeds() {
	local iface
	iface="${NET_IFACE:-$(default_iface)}"
	local rx_path="/sys/class/net/${iface}/statistics/rx_bytes"
	local tx_path="/sys/class/net/${iface}/statistics/tx_bytes"

	if [[ ! -f "$rx_path" ]]; then
		echo "0 0"
		return
	fi

	local rx1 tx1 rx2 tx2
	rx1=$(cat "$rx_path")
	tx1=$(cat "$tx_path")
	sleep 1
	rx2=$(cat "$rx_path")
	tx2=$(cat "$tx_path")

	echo "$(((rx2 - rx1) / 1024)) $(((tx2 - tx1) / 1024))"
}

# Pick a colour based on a percentage value (0-100)
pct_color() {
	local pct=$1
	if ((pct >= 90)); then
		echo "#ff5555"
	elif ((pct >= 70)); then
		echo "#ffb86c"
	elif ((pct >= 40)); then
		echo "#f1fa8c"
	else
		echo "#8fce6a"
	fi
}

# Pick a colour based on temperature
temp_color() {
	local t=$1
	[[ "$t" == "N/A" ]] && {
		echo "#bd93f9"
		return
	}
	if ((t >= 90)); then
		echo "#ff5555"
	elif ((t >= 75)); then
		echo "#ffb86c"
	elif ((t >= 60)); then
		echo "#f1fa8c"
	else
		echo "#8fce6a"
	fi
}

# Prints an icon. The critical blink in style.css only reaches icons without a
# colour of their own, so every icon that isn't critical gets one.
stat_icon() {
	local icon=$1 value=${2:-0}
	if ((value >= 90)); then
		printf '%s' "$icon"
	else
		printf "<span foreground='#b9cbe7'>%s</span>" "$icon"
	fi
}

# ── Gather data ──────────────────────────────────────────────────────────────

# Run cpu sampling and network sampling concurrently to cut wall time.
# cpu_tmp and net_tmp are temp files for subprocess output.
cpu_tmp=$(mktemp)
net_tmp=$(mktemp)
trap 'rm -f "$cpu_tmp" "$net_tmp"' EXIT

get_cpu_usage >"$cpu_tmp" &
get_net_speeds >"$net_tmp" &
wait

read -ra core_pcts <"$cpu_tmp"
read -r net_dl net_ul <"$net_tmp"
net_dl_short=$(format_speed "$net_dl")
net_ul_short=$(format_speed "$net_ul")

read -r ram_used ram_total <<<"$(get_ram)"
temp=$(get_temp)

# ── Build display strings ────────────────────────────────────────────────────

core_lines=""
core_bar_text=""
num_cores=${#core_pcts[@]}

bar_chars=("▁" "▂" "▃" "▄" "▅" "▆" "▇" "█")

for i in "${!core_pcts[@]}"; do
	p=${core_pcts[$i]}
	col=$(pct_color "$p")

	idx=$((p * 7 / 100))
	# idx can only reach 7 at p=100; clamp is a no-op in practice but kept for safety
	((idx > 7)) && idx=7
	bar="${bar_chars[$idx]}"

	core_bar_text+="<span foreground='${col}'>${bar}</span>"

	filled=$((p / 10))
	empty=$((10 - filled))

	# FIX #4: guard against seq 1 0 producing output on some systems
	bar_filled=""
	bar_empty=""
	((filled > 0)) && bar_filled=$(printf '█%.0s' $(seq 1 "$filled"))
	((empty > 0)) && bar_empty=$(printf '░%.0s' $(seq 1 "$empty"))

	core_lines+="C${i}  <span foreground='${col}'>${bar_filled}${bar_empty}</span>  ${p}%\n"
done

# FIX #3: use awk for float-safe RAM percentage instead of bash integer arithmetic
ram_pct=$(awk "BEGIN {printf \"%d\", ($ram_used / $ram_total) * 100}")
ram_col=$(pct_color "$ram_pct")

temp_col=$(temp_color "$temp")
temp_display="${temp}°C"
[[ "$temp" == "N/A" ]] && temp_display="N/A"

# FIX #5: normalise temp to an integer for safe numeric comparisons;
# use 0 when temp is N/A so all ((temp_int >= N)) tests safely return false.
temp_int=0
[[ "$temp" =~ ^[0-9]+$ ]] && temp_int=$temp

# ── Compose Waybar JSON output ───────────────────────────────────────────────

ram_text=$(printf '%-10s' "${ram_used}/${ram_total}G")
# A third digit uses up one of the spaces after it, so the bar doesn't shift
temp_gap="  "
((temp_int >= 100)) && temp_gap=" "

text="\
$(stat_icon "󰍛") ${core_bar_text} \
$(stat_icon "󰘚" "$ram_pct") <span foreground='${ram_col}'>${ram_text}</span> \
$(stat_icon "󱃃" "$temp_int") <span foreground='${temp_col}'>${temp_display}</span>${temp_gap}\
$(stat_icon "󰇚") <span foreground='#8fce6a'>${net_dl_short}</span> \
$(stat_icon "󰕒") <span foreground='#8fce6a'>${net_ul_short}</span> \
"

tooltip_header="<b>System Monitor</b>\n\n"
tooltip_cpu="<b> CPU — ${num_cores} cores</b>\n${core_lines}\n"
tooltip_ram="<b> RAM</b>\n<span foreground='${ram_col}'>${ram_used} GiB used / ${ram_total} GiB total  (${ram_pct}%)</span>\n\n"
tooltip_temp="<b>󰔄 Temperature</b>\n<span foreground='${temp_col}'>${temp_display}</span>\n\n"
tooltip_net="<b>󰇚 Network</b>\n<span>↓ ${net_dl} KiB/s  ↑ ${net_ul} KiB/s</span>"
tooltip="${tooltip_header}${tooltip_cpu}${tooltip_ram}${tooltip_temp}${tooltip_net}"

# Determine overall class for CSS theming
# FIX #5: use $temp_int so numeric comparison is always safe
if ((ram_pct >= 90)) || ((temp_int >= 90)); then
	css_class="critical"
elif ((ram_pct >= 70)) || ((temp_int >= 75)); then
	css_class="warning"
else
	css_class="normal"
fi

# FIX #6: use jq for safe JSON serialisation — handles quotes, newlines,
# Pango markup characters, and any other special chars automatically.
jq -cn \
	--arg text "$text" \
	--arg tooltip "$(printf '%b' "$tooltip")" \
	--arg class "$css_class" \
	'{text: $text, tooltip: $tooltip, class: $class}'
