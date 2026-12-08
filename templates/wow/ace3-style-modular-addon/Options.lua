local _, ns = ...

function ns:InitOptions()
    local panel = CreateFrame("Frame")
    panel.name = self.name

    local title = panel:CreateFontString(nil, "ARTWORK", "GameFontNormalLarge")
    title:SetPoint("TOPLEFT", 16, -16)
    title:SetText(self.name .. " Settings")

    local cb = CreateFrame("CheckButton", nil, panel, "InterfaceOptionsCheckButtonTemplate")
    cb:SetPoint("TOPLEFT", title, "BOTTOMLEFT", 0, -12)
    if cb.Text then cb.Text:SetText("Enable Tracker Module") end
    cb:SetChecked(self.db.profile.enabled)
    cb:SetScript("OnClick", function(btn)
        self.db.profile.enabled = btn:GetChecked() and true or false
    end)

    if Settings and Settings.RegisterCanvasLayoutCategory then
        local cat = Settings.RegisterCanvasLayoutCategory(panel, self.name)
        Settings.RegisterAddOnCategory(cat)
        self.settingsCategory = cat
    elseif InterfaceOptions_AddCategory then
        InterfaceOptions_AddCategory(panel)
    end

    self:RegisterChatCommand("acedemo", function(msg)
        if msg == "reset" then
            ns:ResetProfile()
        elseif Settings and ns.settingsCategory then
            Settings.OpenToCategory(ns.settingsCategory:GetID())
        end
    end)
end
