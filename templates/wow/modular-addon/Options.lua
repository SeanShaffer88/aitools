local _, ns = ...

local panel = CreateFrame("Frame")
panel.name = ns.L.SETTINGS_TITLE

local title = panel:CreateFontString(nil, "ARTWORK", "GameFontNormalLarge")
title:SetPoint("TOPLEFT", 16, -16)
title:SetText(ns.L.SETTINGS_TITLE)

if Settings and Settings.RegisterCanvasLayoutCategory then
  local category = Settings.RegisterCanvasLayoutCategory(panel, panel.name)
  Settings.RegisterAddOnCategory(category)
  ns.settingsCategoryId = category:GetID()
end
