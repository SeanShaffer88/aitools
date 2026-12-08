local ADDON_NAME, ns = ...

local frame = CreateFrame("Frame")
frame:RegisterEvent("ADDON_LOADED")
frame:RegisterEvent("PLAYER_LOGIN")

local DEFAULTS = {
  schemaVersion = 1,
  enabled = true,
}

local function applyDefaults(dst, src)
  for k, v in pairs(src) do
    if dst[k] == nil then
      dst[k] = v
    end
  end
end

function ns.Print(msg)
  DEFAULT_CHAT_FRAME:AddMessage("|cff33ff99" .. ADDON_NAME .. "|r: " .. tostring(msg))
end

frame:SetScript("OnEvent", function(_, event, arg1)
  if event == "ADDON_LOADED" and arg1 == ADDON_NAME then
    MyAddonDB = MyAddonDB or {}
    applyDefaults(MyAddonDB, DEFAULTS)
    ns.db = MyAddonDB
  elseif event == "PLAYER_LOGIN" then
    if ns.db and ns.db.enabled then
      local name = UnitName("player")
      ns.Print("Loaded for " .. tostring(name))
    end
  end
end)

SLASH_MYADDON1 = "/myaddon"
SlashCmdList.MYADDON = function(msg)
  local cmd = (msg or ""):lower():match("^%s*(%S*)")
  if cmd == "toggle" then
    ns.db.enabled = not ns.db.enabled
    ns.Print("Enabled = " .. tostring(ns.db.enabled))
  else
    ns.Print("Usage: /myaddon toggle")
  end
end
