#!/usr/bin/env bash
# waybar-media.sh: shows the playing (or else paused) media player
# Replaces Waybar's mpris module, which keeps showing the last track when a
# player stops without quitting (e.g. Chromium after its media tab is closed).
# Prints nothing when no media is active, which hides the module.
# Dependencies: playerctl, jq

players=$(timeout 5 playerctl -a status --format '{{status}} {{playerInstance}}' 2>/dev/null)
active=$(grep -m1 '^Playing ' <<<"$players" || grep -m1 '^Paused ' <<<"$players") || exit 0
read -r status instance <<<"$active"

# Titles may contain newlines, so separate the fields with a control character
sep=$'\x1f'
timeout 5 playerctl -p "$instance" metadata \
	--format "{{title}}$sep{{artist}}$sep{{album}}" 2>/dev/null |
	jq -Rsc --arg status "${status,,}" --arg player "${instance%%.*}" '
	def clean: (. // "") | gsub("\\s+"; " ") | ltrimstr(" ") | rtrimstr(" ");
	def icon: {
		chromium: "\uf268", firefox: "\uf269", spotify: "\uf1bc", vlc: "\udb81\udd7c"
	}[.] // "\uf001";

	(split("\u001f") | [(.[0], .[1], .[2]) | clean]) as [$title, $artist, $album]
	| ([$title, $artist] | map(select(. != "")) | join(" - ")) as $full
	# Up to 40 characters: the artist is dropped if it does not fit, a long title is cut
	| (if ($full | length) <= 40 then $full
	   else (if $title != "" then $title else $artist end)
		| if length > 40 then .[:37] + "..." else . end
	   end | @html) as $track
	| {
		text: (
			($player | icon) + " "
			+ (if $status == "playing" then "\uf04b \($track)" else "\uf04c <i>\($track)</i>" end)
		),
		tooltip: (
			"\($player): " + ([$artist, $title] | map(select(. != "")) | join(" - "))
			+ (if $album != "" then " (\($album))" else "" end) | @html
		),
		class: $status
	  }'
