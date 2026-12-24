return {
	"apyra/nvim-unity-sync",
	dependencies = {
		{
			"nvim-tree/nvim-tree.lua",
			version = "*",
			lazy = true,
			dependencies = {
				"nvim-tree/nvim-web-devicons",
			},
			config = function()
				require("nvim-tree").setup({})
			end,
		},
	},
	lazy = true,
	config = function()
		require("unity.plugin").setup({
			-- Configs here (Optional)
		})
	end,
	ft = "cs",
}
