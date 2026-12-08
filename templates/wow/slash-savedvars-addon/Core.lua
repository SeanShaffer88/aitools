local ADDON_NAME, ns = ...

local frame = CreateFrame("Frame")
frame:RegisterEvent("ADDON_LOADED")
frame:SetScript("OnEvent", function(_, event, arg1)
  if event == "ADDON_LOADED" and arg1 == ADDON_NAME then
    SlashDBAddonDB = ns.MigrateDB(SlashDBAddonDB)
    ns.db = SlashDBAddonDB
  end
end)

ns.RegisterSlashCommand("status", function()
  DEFAULT_CHAT_FRAME:AddMessage("SlashDBAddon v" .. tostring(ns.db and ns.db.schemaVersion or 0))
end)
ns.RegisterSlashCommand("help", function()
  DEFAULT_CHAT_FRAME:AddMessage("Commands: /slashdb status | /slashdb help")
end)

SLASH_SLASHDBADDON1 = "/slashdb"
SlashCmdList.SLASHDBADDON = ns.DispatchSlash
