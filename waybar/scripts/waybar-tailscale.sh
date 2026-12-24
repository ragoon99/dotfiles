#!/usr/bin/env bash
# waybar-tailscale.sh: shows whether Tailscale is connected
# Dependencies: tailscale, jq

status=$(timeout 5 tailscale status --json 2>/dev/null)
if [[ -z "$status" ]]; then
	jq -cn '{text: "󰖂", tooltip: "Tailscale: not running", class: "disconnected"}'
	exit 0
fi

jq -c '
	[.Peer // {} | .[]] as $peers
	| ([$peers[] | select(.ExitNode)][0].HostName) as $exit
	| if .BackendState == "Running" and .Self.Online then {
		text: "󰖂",
		tooltip: (
			"Tailscale: connected\nIP: \(.Self.TailscaleIPs[0] // "?")"
			+ "\nDevices online: \([$peers[] | select(.Online)] | length)/\($peers | length)"
			+ (if $exit then "\nExit node: \($exit | @html)" else "" end)
		),
		class: "connected"
	  } else {
		text: "󰖂",
		tooltip: "Tailscale: \(if .BackendState == "Running" then "offline" else .BackendState end)",
		class: "disconnected"
	  } end' <<<"$status"
