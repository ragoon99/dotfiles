#!/usr/bin/env bash
# waybar-updates.sh: number of pending Arch repo updates, hidden when there are none
# Dependencies: pacman-contrib (checkupdates), jq

retry_delay="${RETRY_DELAY:-30}"
max_listed=20

# checkupdates exits 0 with updates, 2 with none, 1 on failure.
# Retry failures: at login the network is often not up yet.
for attempt in 1 2 3; do
	updates=$(checkupdates --nocolor 2>/dev/null)
	rc=$?
	((rc == 0 || rc == 2)) && break
	((attempt < 3)) && sleep "$retry_delay"
done

if ((rc != 0 && rc != 2)); then
	jq -cn '{text: "󰚰 ?", tooltip: "Could not check for updates", class: "error"}'
	exit 0
fi

jq -cn --arg updates "$updates" --argjson max "$max_listed" '
	($updates | split("\n") | map(select(. != ""))) as $list
	| ($list | length) as $n
	| if $n == 0 then {text: ""}
	  else {
		text: "󰚰 \($n)",
		tooltip: (
			"\($n) pending update\(if $n == 1 then "" else "s" end)\n\n"
			+ ($list[:$max] | join("\n") | @html)
			+ (if $n > $max then "\n… and \($n - $max) more" else "" end)
		),
		class: "pending"
	  } end'
