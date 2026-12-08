local _, ns = ...
local panel = CreateFrame("Frame")
panel.name = "FrameDemo"
if Settings and Settings.RegisterCanvasLayoutCategory then
  local cat = Settings.RegisterCanvasLayoutCategory(panel, "FrameDemo")
  Settings.RegisterAddOnCategory(cat)
  ns.settingsCategory = cat
end
