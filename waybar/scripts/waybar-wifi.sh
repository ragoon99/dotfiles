#!/usr/bin/env bash
# waybar-wifi.sh: Wi-Fi picker popup, opened from the bar's network icon
# Dependencies: iwd (iwctl), systemd (busctl), jq, rofi, notify-send, hyprctl

theme="${BASH_SOURCE[0]%/*}/../popup_menus/wifi.rasi"
iwd=net.connman.iwd
bus() { busctl --system --json=short --timeout=45 "$@" 2>/dev/null; }
objects() { bus call $iwd / org.freedesktop.DBus.ObjectManager GetManagedObjects; }
notify() { notify-send -a Wi-Fi -i network-wireless "$@"; }

# Popup width and distance from the right screen edge, also needed by clicked_trash
width=420
offset=110
popup() {
	rofi -dmenu -theme "${popup_theme:-$theme}" -theme-str "window { width: ${width}px; x-offset: -${offset}px; }" \
		-me-select-entry "" -me-accept-entry MousePrimary "$@"
}

# Rofi can't make an icon inside a row clickable, so work out from the mouse
# position whether the click that just closed the list was on the trash icon
clicked_trash() {
	jq -en --argjson c "$(hyprctl cursorpos -j)" --argjson m "$(hyprctl monitors -j)" \
		--argjson right $((width + offset)) '
		$m[] | select(.focused) | select($c.y - .y > 90)
		| $c.x - (.x + .width / .scale - $right) | . >= 10 and . < 37' >/dev/null 2>&1
}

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
			connected: .Connected.data, saved: (.KnownNetwork != null),
			known: (.KnownNetwork.data // "")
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
		# Shorten long names so the state after them is never cut off
		| (if .connected then 20 else 25 end) as $max
		| (.name | gsub("[[:cntrl:]]"; " ")
		   | if length > $max then .[:$max - 1] + "…" else . end | @html) as $label
		# Every row has the trash icon, invisible if not saved, to keep columns aligned
		| (if .saved then "60%" else "1" end) as $trash
		| "<span size=\"small\" alpha=\"\($trash)\">󰆴</span>  \($icon)  \($label)"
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

# Asks first: forgetting deletes the saved password (and disconnects if in use)
forget() {
	local name=$1 known=$2 connected=$3 label="Forget" choice
	[[ $connected == true ]] && label="Forget and disconnect"
	choice=$(popup -markup-rows -format i -p "Forget $name?" \
		-theme-str 'inputbar { children: [ "prompt" ]; }' <<<"Cancel"$'\n'"<span foreground=\"#ff5555\">󰆴  $label</span>") || return 1
	[[ $choice == 1 ]] || return 1
	if bus call $iwd "$known" $iwd.KnownNetwork Forget >/dev/null; then
		notify "Forgot $name"
	else
		notify "Couldn't forget $name"
	fi
}

# Theme for the password box that restores the typed text $1. Enter submits the
# text rather than picking the eye row, so that row isn't drawn as selected.
password_theme() {
	local text=${1//\\/\\\\} # escape \ and " for rofi's config
	cat <<-EOF
		@import "$(realpath "$theme")"
		configuration {
			filter: "${text//\"/\\\"}";
		}
		element selected {
			background-color: transparent;
		}
	EOF
}

# Asks for the password of network $1. Clicking the eye row reopens the box with
# the text shown or hidden.
ask_password() {
	local message typed="" row="󰈈  Show password" hide=(-password) reply
	message=$(jq -Rr @html <<<"$1")
	while true; do
		# The theme goes through a pipe, so the password isn't written to disk.
		# "permanent" keeps the row visible while typing.
		reply=$(printf '%s\0permanent\x1ftrue\n' "$row" |
			popup_theme=<(password_theme "$typed") popup "${hide[@]}" -format 'i f' \
				-kb-accept-custom Return,KP_Enter -kb-accept-entry Control+j \
				-p "Password" -mesg "$message") || return 1
		typed=${reply#* }
		[[ ${reply%% *} == 0 ]] || break # -1: Enter was pressed
		if ((${#hide[@]})); then
			hide=() row="󰈉  Hide password"
		else
			hide=(-password) row="󰈈  Show password"
		fi
	done
	printf '%s' "$typed"
}

exec 3< <(produce)
producer=$!
# -no-custom would make rofi wait for the whole scan before opening
index=$(popup -i -markup-rows -format i -async-pre-read 0 -p "Wi-Fi" <&3) || exit 0
clicked_trash && trash=true || trash=false
exec 3<&-
((index >= 0)) || exit 0 # typed text that matches no network

network=$(sed -n "$((index + 1))p" "$list")
[[ -z "$network" ]] && exit 0
{
	read -r path
	read -r type
	read -r connected
	read -r saved
	read -r known
	IFS= read -r name
} < <(jq -r '.path, .type, .connected, .saved, .known, .name' <<<"$network")

if [[ $saved == true && $trash == true ]]; then
	forget "$name" "$known" "$connected"
	exit
fi
[[ $connected == true ]] && exit 0

if [[ $saved == true || $type == open ]]; then
	bus call $iwd "$path" $iwd.Network Connect >/dev/null
elif [[ $type == psk ]]; then
	password=$(ask_password "$name") || exit 0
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
