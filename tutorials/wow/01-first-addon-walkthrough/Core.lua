local ADDON_NAME, ns = ...
ns.greetings = 0

local f = CreateFrame("Frame")
f:RegisterEvent("PLAYER_LOGIN")
f:SetScript("OnEvent", function()
  ns.greetings = ns.greetings + 1
  DEFAULT_CHAT_FRAME:AddMessage(ADDON_NAME .. ": Hello " .. tostring(UnitName("player")))
end)

SLASH_STARTERADDON1 = "/starter"
SlashCmdList.STARTERADDON = function(msg)
  ns.greetings = ns.greetings + 1
  DEFAULT_CHAT_FRAME:AddMessage(ADDON_NAME .. ": " .. (msg ~= "" and msg or "ping"))
end
_G.StarterAddonNS = ns
