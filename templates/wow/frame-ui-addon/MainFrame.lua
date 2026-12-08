local _, ns = ...

local f = _G.FrameDemoMain or CreateFrame("Frame", "FrameDemoMain", UIParent)
f:SetSize(280, 160)
f:SetMovable(true)
f:EnableMouse(true)
f:RegisterForDrag("LeftButton")
f:SetScript("OnDragStart", f.StartMoving)
f:SetScript("OnDragStop", f.StopMovingOrSizing)
ns.mainFrame = f

SLASH_FRAMEDEMO1 = "/framedemo"
SlashCmdList.FRAMEDEMO = function()
  if f:IsShown() then f:Hide() else f:Show() end
end
