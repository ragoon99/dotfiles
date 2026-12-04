local LEADER_KEY = "ctrl+a"

--- Helper function for binding key
---@param key string
---@param command string
---@param extra_args table | nil
local function global_bind(key, command, extra_args)
	rex.bind(LEADER_KEY .. ">" .. key, command, extra_args)
end

local mappings = {
	{ "\\", "pane.split", { direction = "right" } },
	{ "-", "pane.split", { direction = "down" } },
	{ "j", "pane.focus.down" },
	{ "k", "pane.focus.up" },
	{ "h", "pane.focus.left" },
	{ "l", "pane.focus.right" },

	{ "shift+j", "pane.move.down" },
	{ "shift+k", "pane.move.up" },
	{ "shift+h", "pane.move.left" },
	{ "shift+l", "pane.move.right" },

	{ "f", "pane.float" },
	{ "m", "pane.minimize_floating" },

	{ "x", "pane.close" },

	{ "r", "client.config.reload" },
}

for _, map in ipairs(mappings) do
	global_bind(unpack(map))
end

rex.bind("ctrl+-", "pane.resize", { direction = "up", amount = 2 })
rex.bind("ctrl+shift+-", "pane.resize", { direction = "down", amount = 2 })
rex.bind("ctrl+[", "pane.resize", { direction = "left", amount = 2 })
rex.bind("ctrl+]", "pane.resize", { direction = "right", amount = 2 })
