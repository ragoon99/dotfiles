-- See https://wiki.hypr.land/Configuring/Basics/Window-Rules/
-- and https://wiki.hypr.land/Configuring/Basics/Workspace-Rules/

hl.window_rule({
	-- Ignore maximize requests from all apps. You'll probably like this.
	name = "suppress-maximize-events",
	match = { class = ".*" },

	suppress_event = "maximize",
})

hl.window_rule({
	-- Fix some dragging issues with XWayland
	name = "fix-xwayland-drags",
	match = {
		class = "^$",
		title = "^$",
		xwayland = true,
		float = true,
		fullscreen = false,
		pin = false,
	},

	no_focus = true,
})

-- Hyprland-run windowrule
hl.window_rule({
	name = "move-hyprland-run",
	match = { class = "hyprland-run" },

	move = "20 monitor_h-120",
	float = true,
})

hl.window_rule({
	name = "pip",
	match = { title = "^Picture-in-Picture$|^Picture in picture$" },

	float = true,
	pin = true,
	content = "video",
	dim_around = false,

	no_anim = true,
	no_blur = true,
	no_shadow = true,
	opaque = true,

	size = "445 255",
	move = "1464 816",
})

hl.window_rule({
	name = "godot",
	match = {
		initial_title = "Godot",
		initial_class = "negative:Godot", -- not the editor itself
	},
	float = true,
})

hl.window_rule({
	name = "steam",
	match = {
		class = "^[Ss]team$",
		title = "^Steam$",
	},
	workspace = "5",
})

hl.window_rule({
	name = "games_fullscreen",
	match = { class = "^steam_app_.*$" },
	fullscreen = true,
	sync_fullscreen = true,
})

hl.workspace_rule({ workspace = "1", persistent = true })
hl.workspace_rule({ workspace = "2", persistent = true })
hl.workspace_rule({ workspace = "3", persistent = true })
hl.workspace_rule({ workspace = "4", persistent = true })
hl.workspace_rule({ workspace = "5", persistent = true })
hl.workspace_rule({ workspace = "6", persistent = true })
hl.workspace_rule({ workspace = "7", persistent = true })
