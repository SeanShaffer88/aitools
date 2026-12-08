local _, ns = ...
local Tracker = ns.RegisterModule("Tracker", { sessions = 0 })

function Tracker:OnInitialize(db)
  self.db = db
  self.frame = CreateFrame("Frame")
  self.frame:RegisterEvent("PLAYER_REGEN_DISABLED")
  self.frame:RegisterEvent("PLAYER_REGEN_ENABLED")
  self.frame:SetScript("OnEvent", function(_, event)
    if event == "PLAYER_REGEN_DISABLED" then
      self.sessions = self.sessions + 1
      self.startTime = GetTime()
    elseif event == "PLAYER_REGEN_ENABLED" and self.startTime then
      self.lastDuration = GetTime() - self.startTime
    end
  end)
end
