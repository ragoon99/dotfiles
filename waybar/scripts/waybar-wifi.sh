#!/usr/bin/env bash
# waybar-wifi.sh: Wi-Fi picker popup, opened from the bar's network icon
# Dependencies: iwd (iwctl), systemd (busctl), jq, rofi, notify-send

theme="${BASH_SOURCE[0]%/*}/../popup_menus/wifi.rasi"
iwd=net.connman.iwd
bus() { busctl --system --json=short --timeout=45 "$@" 2>/dev/null; }
objects() { bus call $iwd / org.freedesktop.DBus.ObjectManager GetManagedObjects; }
notify() { notify-send -a Wi-Fi -i network-wireless "$@"; }

pgrep -x rofi >/dev/null && exit 0

IFS=$'\t' read -r station device < <(objects | jq -r --arg s $iwd.Station --arg d $iwd.Device \
	'.data[0] | to_entries[] | select(.value[$s]) | [.key, .value[$d].Name.data] | @tsv')
if [[ -z "$station" ]]; then
	notify "Wi-Fi unavailable" "No Wi-Fi device found, or iwd isn't running."
	exit 1
fi

list=$(mktemp)
trap '[[ -n "$producer" ]] && kill "$producer" 2>/dev/null; rm -f "$list" "$list.new"' EXIT

# One JSON object per network: connected first, then saved, then the rest by signal
networks() {
	jq -cn --argjson order "$(bus call $iwd "$station" $iwd.Station GetOrderedNetworks)" \
		--argjson objs "$(objects)" --arg n $iwd.Network '
		[$order.data[0][] | . as [$path, $signal] | $objs.data[0][$path][$n] | select(.) | {
			path: $path, signal: ($signal / 100), name: .Name.data, type: .Type.data,
			connected: .Connected.data, saved: (.KnownNetwork != null)
		}] | sort_by((.connected | not), (.saved | not))[]' 2>/dev/null
}

# Appends networks not listed yet to $list and prints their popup rows
add_rows() {
	networks | jq -c --slurpfile seen "$list" \
		'select(.path as $p | all($seen[]; .path != $p))' >"$list.new"
	cat "$list.new" >>"$list"
	jq -r '
		(if .signal >= -55 then 3 elif .signal >= -67 then 2 elif .signal >= -78 then 1 else 0 end) as $bars
		| (if .type == "open" then "󰤟 󰤢 󰤥 󰤨" else "󰤡 󰤤 󰤧 󰤪" end | split(" ")[$bars]) as $icon
		| (if .connected then "connected" elif .saved then "saved"
		   elif .type == "open" then "open" else "" end) as $state
		| "\($icon)  \(.name | gsub("[[:cntrl:]]"; " ") | @html)"
		  + (if $state != "" then "  <span size=\"small\" alpha=\"60%\">\($state)</span>" else "" end)
	' "$list.new"
	rm -f "$list.new"
}

# Shows what iwd already knows right away, then adds the results of a fresh scan
produce() {
	add_rows
	bus call $iwd "$station" $iwd.Station Scan >/dev/null
	for _ in {1..40}; do
		sleep 0.25
		[[ "$(bus get-property $iwd "$station" $iwd.Station Scanning | jq .data)" == true ]] || break
	done
	add_rows
}

exec 3< <(produce)
producer=$!
# -no-custom would make rofi wait for the whole scan before opening
index=$(rofi -dmenu -i -markup-rows -format i -async-pre-read 0 \
	-p "Wi-Fi" -theme "$theme" <&3) || exit 0
exec 3<&-
((index >= 0)) || exit 0 # typed text that matches no network

network=$(sed -n "$((index + 1))p" "$list")
[[ -z "$network" ]] && exit 0
{
	read -r path
	read -r type
	read -r connected
	read -r saved
	IFS= read -r name
} < <(jq -r '.path, .type, .connected, .saved, .name' <<<"$network")

[[ $connected == true ]] && exit 0

if [[ $saved == true || $type == open ]]; then
	bus call $iwd "$path" $iwd.Network Connect >/dev/null
elif [[ $type == psk ]]; then
	password=$(rofi -dmenu -password -l 0 -p "Password" -theme "$theme" \
		-mesg "$(jq -r '.name | @html' <<<"$network")" </dev/null) || exit 0
	if ((${#password} < 8 || ${#password} > 63)); then
		notify "Couldn't connect to $name" "Wi-Fi passwords are 8 to 63 characters long."
		exit 1
	fi
	iwctl --passphrase "$password" station "$device" connect "$name" >/dev/null 2>&1
else
	notify "Can't connect to $name" "$type networks have to be set up in iwd first."
	exit 1
fi

if [[ "$(bus get-property $iwd "$path" $iwd.Network Connected | jq .data)" == true ]]; then
	notify "Connected to $name"
else
	notify "Couldn't connect to $name" "Check the password and signal, then try again."
	exit 1
fi
