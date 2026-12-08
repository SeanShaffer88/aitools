local ADDON_NAME, ns = ...
local f = CreateFrame("Frame")
f:RegisterEvent("ADDON_LOADED")
f:RegisterEvent("PLAYER_REGEN_DISABLED")

f:SetScript("OnEvent", function(_, event, arg1)
  if event == "ADDON_LOADED" and arg1 == ADDON_NAME then
    EventLoggerDB = EventLoggerDB or { schemaVersion = 2, combatCount = 0 }
    if (EventLoggerDB.schemaVersion or 1) < 2 then
      EventLoggerDB.combatCount = EventLoggerDB.count or 0
      EventLoggerDB.count = nil
      EventLoggerDB.schemaVersion = 2
    end
    ns.db = EventLoggerDB
  elseif event == "PLAYER_REGEN_DISABLED" and ns.db then
    ns.db.combatCount = ns.db.combatCount + 1
  end
end)
_G.EventLoggerNS = ns
