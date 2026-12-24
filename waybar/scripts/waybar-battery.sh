#!/usr/bin/env bash
# waybar-battery.sh: battery module that shows a separate icon for a faulty battery
# (Waybar's built-in module can't change its icon based on health)
# Dependencies: bash, jq

psu="${PSU_DIR:-/sys/class/power_supply}"
bat="$psu/BAT0"
ac="$psu/AC0"
fault_health=25 # faulty when full capacity drops below this % of the design capacity

icons=("󰂎" "󰁺" "󰁻" "󰁼" "󰁽" "󰁾" "󰁿" "󰂀" "󰂁" "󰂂" "󰁹")
icons_charging=("󰢟" "󰢜" "󰂆" "󰂇" "󰂈" "󰢝" "󰂉" "󰢞" "󰂊" "󰂋" "󰂅")
icon_fault="󰂃"

# Prints a sysfs value, or the fallback when it is missing or unreadable
value() {
	local v=""
	[[ -r "$1" ]] && read -r v 2>/dev/null <"$1"
	echo "${v:-$2}"
}

# No battery: empty text hides the module
if [[ "$(value "$bat/present" 0)" != 1 ]]; then
	echo '{"text": ""}'
	exit 0
fi

capacity=$(value "$bat/capacity" 0)
status=$(value "$bat/status" Unknown)
online=$(value "$ac/online" 0)
now=$(value "$bat/energy_now" 0)
full=$(value "$bat/energy_full" 0)
design=$(value "$bat/energy_full_design" 0)
power=$(value "$bat/power_now" 0)
power=${power#-}

# Health stays unknown (never faulty) if the design capacity isn't reported
health=""
((design > 0)) && health=$((full * 100 / design))

case "$status" in
Charging) state=charging ;;
Full) state=full ;;
Discharging) state=discharging ;;
*) ((online)) && state=plugged || state=discharging ;;
esac

idx=$((capacity / 10))
((idx > 10)) && idx=10
icon=${icons[$idx]}
[[ $state == charging ]] && icon=${icons_charging[$idx]}

classes=("$state")
if ((capacity <= 15)); then
	classes+=(critical)
elif ((capacity <= 30)); then
	classes+=(warning)
fi

tooltip=""
if [[ -n "$health" ]] && ((health < fault_health)); then
	icon=$icon_fault
	classes+=(faulty)
	tooltip=$'Battery faulty, needs replacing\n'
fi

case "$state" in
charging) text="󱐋 $icon" ;;
plugged) text=" $icon" ;;
*) text=" $icon " ;;
esac

# Time left, shown on click; falls back to the percentage
detail="${capacity}%"
if ((power > 0)); then
	mins=""
	[[ $state == discharging ]] && mins=$((now * 60 / power))
	[[ $state == charging ]] && mins=$(((full - now) * 60 / power))
	[[ -n "$mins" ]] && detail="$((mins / 60))h $((mins % 60))min"
fi

printf -v watts '%d.%d' $((power / 1000000)) $((power % 1000000 / 100000))
tooltip+="Level: ${capacity}% (${status})"$'\n'"Power Draw: ${watts}W"$'\n'"Health: ${health:-?}%"

jq -cn --arg text "$text" --arg alt "$detail" --arg tooltip "$tooltip" \
	'{text: $text, alt: $alt, tooltip: $tooltip, class: $ARGS.positional}' \
	--args "${classes[@]}"
