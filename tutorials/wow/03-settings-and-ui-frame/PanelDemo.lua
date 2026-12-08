local _, ns = ...
local panel = CreateFrame("Frame")
panel.name = "PanelDemo"
if Settings and Settings.RegisterCanvasLayoutCategory then
  local cat = Settings.RegisterCanvasLayoutCategory(panel, "PanelDemo")
  Settings.RegisterAddOnCategory(cat)
  ns.categoryId = cat:GetID()
end
