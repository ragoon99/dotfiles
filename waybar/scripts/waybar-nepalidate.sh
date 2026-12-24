#!/usr/bin/env bash
# waybar-nepalidate.sh: Nepali date, cached so the web API is only asked once a day
# Dependencies: scripts/nepalidate.sh (curl, jq)

source_script="${NEPALIDATE:-$HOME/dotfiles/scripts/nepalidate.sh}"
cache="${XDG_CACHE_HOME:-$HOME/.cache}/waybar/nepalidate"
today=$(TZ=Asia/Kathmandu date +%F)

cached_day="" cached_text=""
[[ -r "$cache" ]] && IFS='|' read -r cached_day cached_text <"$cache"

if [[ "$cached_day" == "$today" ]]; then
	text=$cached_text
else
	text=$(timeout 10 bash "$source_script" 2>/dev/null |
		jq -r 'select([.year, .month, .day] | all(. != "" and . != "null"))
		       | "\(.year) \(.month) \(.day)"' 2>/dev/null)
	# Same date as yesterday means the API hasn't rolled over yet: hide and retry
	[[ "$text" == "$cached_text" ]] && text=""
	if [[ -n "$text" ]]; then
		mkdir -p "${cache%/*}" && echo "$today|$text" >"$cache"
	fi
fi

jq -cn --arg text "$text" '{text: $text}'
