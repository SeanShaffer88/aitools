local ADDON_NAME, ns = ...
ns.modules = {}

function ns.RegisterModule(name, mod)
  ns.modules[name] = mod
  return mod
end

local bus = CreateFrame("Frame")
bus:RegisterEvent("ADDON_LOADED")
bus:RegisterEvent("PLAYER_LOGIN")

bus:SetScript("OnEvent", function(_, event, arg1)
  if event == "ADDON_LOADED" and arg1 == ADDON_NAME then
    ModularAddonDB = ModularAddonDB or { enabled = true, modules = {} }
    ns.db = ModularAddonDB
  elseif event == "PLAYER_LOGIN" then
    for name, mod in pairs(ns.modules) do
      if mod.OnInitialize then mod:OnInitialize(ns.db) end
      if mod.OnEnable then mod:OnEnable() end
      ns.db.modules[name] = true
    end
  end
end)
